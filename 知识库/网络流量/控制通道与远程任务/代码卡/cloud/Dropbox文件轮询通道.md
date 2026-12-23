# Dropbox 文件轮询通道（R-C2X-119）
语言/运行时：Python 3.11+（`--selftest` 仅用标准库；`--mock` 与 `--run` 使用 `requests` 2.32+） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台；回环 mock 仅绑定 `127.0.0.1`） ｜ 依赖与版本：Python 3.11+ 标准库（`json`、`hashlib`、`hmac`、`urllib.parse`、`http.server`、`dataclasses`、`pathlib` 等）；`requests` 2.32+ 且 <3（PyPI 包名 `requests`，Apache-2.0，安装 `python3 -m pip install "requests>=2.32,<3"`，离线 wheel 安装前核对 SHA-256；`--selftest` 不导入 `requests`） ｜ 前提与权限：仅已授权隔离靶场；Dropbox 测试账号与测试应用，App Folder 权限（仅访问应用专属目录，不选 Full Dropbox），最小 scopes `files.content.read`、`files.content.write`、`files.metadata.read`，不授 `account_info.read`、`sharing.*`、`files.permanent_delete`；refresh token、app key/secret 只从环境变量或测试密钥库读取；出站 443 到获准的 Dropbox API 与内容域；普通用户权限，对 `<CURSOR_STATE>` 目录有读写权限 ｜ 动作：`POST <DROPBOX_API_BASE>/oauth2/token`（`grant_type=refresh_token`、`client_id`、`client_secret`、`refresh_token`）换短期 access token → `POST /2/files/list_folder`（`path=""` 核对 App Folder 根、`path=<INBOX_DIR>` 列任务；`recursive=false`、`include_deleted=false`、`limit=100`）及 `/2/files/list_folder/continue`（`cursor`）找新任务 → `POST <DROPBOX_CONTENT_BASE>/2/files/download`（`Dropbox-API-Arg` 传路径）并校验 `content_hash` → 安全执行 → `POST /2/files/upload`（单请求上限内；大结果走 `upload_session/start`、`append_v2`、`finish`）写 `<OUTBOX_DIR>` → `POST /2/files/move_v2` 移到 `<DONE_DIR>` 并持久化 cursor；401 刷新令牌一次，429 读 `Retry-After`，`path/not_found` 跳过并告警，cursor 失效时重建 ｜ 占位符：`<DROPBOX_API_BASE>`、`<DROPBOX_CONTENT_BASE>`、`<DROPBOX_REFRESH_TOKEN>`、`<APP_KEY>`、`<APP_SECRET>`、`<INBOX_DIR>`、`<OUTBOX_DIR>`、`<DONE_DIR>`、`<CURSOR_STATE>`、`<CONFIG_FILE>`、`<LOCAL_PORT>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-119 的单文件 Python 实现，源文件保存为 `dropbox_poll.py`（UTF-8 无 BOM），面向防守方、SOC/威胁狩猎人员与授权靶场学习者。它用最小可运行代码展示「OAuth2 刷新令牌换短期 access token → 列目录与游标续页 → 下载并校验 `content_hash` → 安全执行 → 单请求或分会话上传结果 → 移动归档并持久化 cursor」的完整链路，并保留 401 刷新一次、429 读 `Retry-After`、`path/not_found` 跳过与 cursor 失效重建等真实协议分支，便于在受控出口代理、Dropbox 测试应用审计日志与主机遥测中逐项核对观测特征。

边界与安全约束：

- **默认只触达本机回环。** `<DROPBOX_API_BASE>` 与 `<DROPBOX_CONTENT_BASE>` 默认 `http://127.0.0.1:8080`；代码与配置示例不写真实 API 域名、公网 IP、真实令牌或外部服务地址。`http` 仅允许 `127.0.0.1`、`::1`、`localhost`，非回环地址强制 `https`；`--mock` 强制把两个基址指向本进程在 `127.0.0.1:<LOCAL_PORT>` 启动的自建 mock 服务，不访问外部网络。
- **凭据不进命令行、不进日志。** `<DROPBOX_REFRESH_TOKEN>`、`<APP_KEY>`、`<APP_SECRET>` 不设命令行选项（避免进入进程命令行、Sysmon 1 与安全日志 4688），只从 `CSKF_*` 环境变量或未入库的 JSON 字段读取；`--mock` 在内存中派生仅本地有效的假凭据。HTTP 传输禁用自动重定向，所有异常文本、`error_summary`、JSONL 日志与 `Dropbox-API-Arg` 路径都经过脱敏，不打印 `Authorization` 头、refresh token 或 access token。
- **最小权限与 App Folder 边界。** 测试应用选 App Folder（不是 Full Dropbox），最小 scopes 为 `files.content.read`、`files.content.write`、`files.metadata.read`；不授 `account_info.read`、`sharing.*`、`files.permanent_delete`。客户端用 `safe_app_folder_path` 拒绝 `..`、空字节与越过 `<INBOX_DIR>`/`<OUTBOX_DIR>`/`<DONE_DIR>` 的路径，并在配置层检查声明的 scope 集合；测试结束后在测试应用控制台吊销 refresh token 并删除应用。
- **不执行任意命令。** 收到授权任务后只做严格 JSON 解析与原子落盘，回执只生成固定 `ping` 响应或长度上限（≤12000 字符）的 `echo` 文本，供教学验证小文件上传与 `upload_session` 分片；不支持 shell、`subprocess`、`eval` 或任意命令执行，不调用 `files/delete` 等破坏性端点。
- **证据状态为 `文档核对`。** 本文按 Dropbox API v2 公开接口语义、OAuth2 令牌刷新规范、D02 约定与 Python/`requests` 文档静态编写核对；编写过程未安装依赖、未运行 `--selftest` 或 `--mock`、未连接真实 Dropbox API，因此不标 `靶场实测`。`校验：` 给出读者在隔离环境应执行的离线检查与预期结果。

本卡不复用自研 D03 信封或 D04 `/poll`、`/result` 接口：下行任务与上行结果都是 Dropbox Files API 的文件内容与元数据，但配置注入、JSON Lines 日志、退出码与错误短码沿用 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头与分段格式沿用 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，写作遵循 [写作规范](../../../../../项目文档/写作规范.md)。同主题对照见 [Graph邮件与OneDrive轮询](Graph邮件与OneDrive轮询.md)、[TelegramBot轮询通道](TelegramBot轮询通道.md)、[Discord网关与Webhook通道](Discord网关与Webhook通道.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **两个基址与两个端点族。** API 调用（`oauth2/token`、`/2/files/list_folder`、`/2/files/list_folder/continue`、`/2/files/move_v2`）走 `<DROPBOX_API_BASE>`；文件传输（`/2/files/download`、`/2/files/upload`、`/2/files/upload_session/*`）走 `<DROPBOX_CONTENT_BASE>`，结果元数据放在响应头 `Dropbox-API-Result`（JSON 字符串）中，而不是响应体。真实服务把 `api` 与 `content` 分域，出口日志会看到两类 TLS 目标；本卡的 mock 把两个基址都指到同一回环端口，但客户端仍严格按配置分别拼接，不混用。
2. **OAuth2 令牌刷新与「401 只刷新一次」。** `POST <DROPBOX_API_BASE>/oauth2/token` 的表单体为 `grant_type=refresh_token`、`client_id=<APP_KEY>`、`client_secret=<APP_SECRET>`、`refresh_token=<DROPBOX_REFRESH_TOKEN>`，返回 `access_token`、`token_type`、`expires_in`（秒）。客户端在 `expires_in - 60` 秒提前刷新；任意 API 调用返回 401 时清除缓存、刷新一次并重放**同一请求**一次，第二次仍 401 则退出 4（`E_AUTH`），避免令牌失效时无限重试。注意 refresh token 长期有效直至吊销，而 access token 短期有效，二者均不得出现在日志或 `stderr` 异常文本中。
3. **`path=""` 与 `<INBOX_DIR>` 的关系。** App Folder 应用的根目录就是应用专属目录，`path=""` 表示列出该根目录。按清单约定，启动新一轮（无本地 cursor 时）先用 `path=""`、`recursive=false`、`include_deleted=false`、`limit=100` 核对根目录与各工作目录的存在性；随后用同样的 `recursive=false`、`include_deleted=false`、`limit=100` 列出 `<INBOX_DIR>` 中的任务文件。若把 `<INBOX_DIR>` 配成 `""`（任务直接放在 App Folder 根），则这两步合并为一次 `path=""` 调用。这里最容易出错的是把 `path=""` 与 `recursive=true` 混用：递归为 false 时根目录列表只包含顶层目录条目，不会自动给出 `<INBOX_DIR>` 内的文件，`<INBOX_DIR>` 非空时必须单独列该目录。
4. **分页游标与 `has_more`。** `POST /2/files/list_folder` 返回 `entries`、`cursor`、`has_more`。`has_more=true` 时必须反复调用 `/2/files/list_folder/continue`（体仅 `{"cursor": "..."}`）直到 `has_more=false`，并把最后一次 `cursor` 持久化到 `<CURSOR_STATE>`；否则每轮只处理前 100 个文件，后续任务会被永久漏掉。本卡在每轮开始从 `<CURSOR_STATE>` 读 cursor 并直接 `continue`，因此一轮只增量取新增条目；全量扫描只在首次运行或 cursor 失效重建时发生。
5. **cursor 失效重建与幂等去重。** `list_folder/continue` 返回 400 且 `error_summary` 含 `invalid_cursor`（如 `expired`/`reset`/`not_found`）时，丢弃本地 cursor，重新从 `path=<INBOX_DIR>` 全量列目录并翻完所有页，取得新 cursor 后覆盖 `<CURSOR_STATE>`。重建会把旧任务重新列出，因此状态文件同时保存 `seen`（已处理任务内容的 SHA-256 列表，上限 500 条）与 `last_task_id`；命中 `seen` 的条目直接跳过，不重复执行或回传。`<CURSOR_STATE>` 损坏时退出 3（不静默归零重放），重建只针对服务端明确返回的 `invalid_cursor`。
6. **下载参数与 `content_hash` 校验。** `POST <DROPBOX_CONTENT_BASE>/2/files/download` 不传 JSON 体，`Dropbox-API-Arg` 头放 `json.dumps({"path": path})`（默认 `ensure_ascii=True` 使头值为 ASCII，兼容 HTTP 头约束）；响应体是原始文件字节，元数据在 `Dropbox-API-Result` 头。Dropbox 的 `content_hash` 是文件内容的 SHA-256 十六进制串；下载后以 `hmac.compare_digest` 比对列表条目或响应头给出的 `content_hash`，不符即退出 3（`E_VERIFY`），**不执行、不移动**。纯文本任务文件与二进制结果文件都按同一规则校验。
7. **上传单请求上限与 `upload_session` 三段式。** 单请求 `/2/files/upload` 带 `Content-Type: application/octet-stream` 与 `Dropbox-API-Arg: {"path", "mode", "autorename", "mute"}`，Dropbox 实际单请求上限为 150 MiB；本卡默认以更保守的 8 MiB（可用 `--upload-threshold` 在靶场调低以触发分片路径）判断是否走会话模式。大文件依次调用 `upload_session/start`（`{"close": false}` + 首块）→ `upload_session/append_v2`（`{"cursor": {"session_id", "offset"}, "close": false}` + 中间块）→ `upload_session/finish`（`{"cursor": {"session_id", "offset"}, "commit": {"path", "mode", "autorename", "mute"}}` + 末块），`offset` 为已发送字节累加值，`finish` 返回的 `content_hash` 须与本地全量 SHA-256 一致。所有上传目标路径都先经 `safe_app_folder_path` 校验在 `<OUTBOX_DIR>` 内。
8. **`move_v2` 与游标持久化的先后顺序。** 上传成功后调用 `POST <DROPBOX_API_BASE>/2/files/move_v2`，把 `<OUTBOX_DIR>/<tid>.json` 移到 `<DONE_DIR>/<tid>.json`（`autorename=false`、`allow_shared_folder=false`）；只有 `move_v2` 也成功，才把该任务哈希加入 `seen` 并把当前 cursor 原子写入 `<CURSOR_STATE>`。这样中途失败时游标不前进，重启会按旧 cursor 重取并靠 `seen` 与 `mode="overwrite"` 实现至少一次语义；任务文件留在 `<INBOX_DIR>` 由 cursor 标记已处理，本卡不调用删除端点，符合最小权限约束。
9. **429 退避与 `Retry-After`。** 任何 API 返回 429 时读取 `Retry-After` 响应头（十进制秒，非法或缺失回退 5 秒，单次封顶 3600 秒），按 ≤2 秒切片休眠以便 Ctrl+C 及时中断，记 `api.rate_limited`（`rc=2`、`E_RATE_LIMIT`），不推进 cursor；连续 30 轮 429 未恢复则退出 2。429 在 OAuth2 令牌端点同样适用，不能只处理文件端点。
10. **`path/not_found` 与范围拒绝。** 下载时若条目已经被测试方移走，服务端返回 `error_summary` 含 `path/not_found`，本卡记 `WARN` `task.missing`（`E_NOT_FOUND`，`rc=1`）并跳过该条目，继续处理后续任务，不终止轮询。若条目路径包含 `..` 或落在 `<INBOX_DIR>`/`<OUTBOX_DIR>`/`<DONE_DIR>` 之外，则记 `path.rejected`（`E_VERIFY`，`rc=3`）并跳过，这类记录对应「App Folder 外的访问尝试」观测面；若配置声明了禁用 scope，则启动前直接退出 1。
11. **凭据与日志脱敏。** `--run` 模式要求三个凭据齐全；`--mock` 模式在内存中生成假凭据并让 mock 校验表单字段。日志只写方法名与路径（如 `list_folder`、`/2/files/upload`），不写完整 URL、`Authorization` 头、`Dropbox-API-Arg` 中的令牌或任务正文；`emit_log` 对已知凭据串与 `sl.<随机串>` 形态的 access token 做二次替换，防止第三方库异常文本带出机密。

## 配置、占位符与日志

占位符只列本卡用到的项。`<CONFIG_FILE>`、`<LOCAL_PORT>`、`<LOG_LEVEL>` 沿用 D02 第 2 节定义；其余 9 个为交接清单指定的通道占位符，按 D02 第 2.1 节相同的四层优先级（命令行 > `CSKF_*` 环境变量 > JSON 小写下划线字段 > 代码内默认值常量）、JSON 字段命名与脱敏规则处理，D02/D18 总表登记由维护者合并，本卡不修改公共文件。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<DROPBOX_API_BASE>`（本卡新增） | url，默认 `http://127.0.0.1:8080` | `dropbox_api_base` | `CSKF_DROPBOX_API_BASE` | `--dropbox-api-base` | API 基址，末尾不带 `/`；拼接 `/oauth2/token`、`/2/files/list_folder`、`/2/files/list_folder/continue`、`/2/files/move_v2`；无 userinfo/查询串/`#`；`http` 仅限回环，其他主机强制 `https`；`--mock` 强制改为 `http://127.0.0.1:<LOCAL_PORT>` |
| `<DROPBOX_CONTENT_BASE>`（本卡新增） | url，默认 `http://127.0.0.1:8080` | `dropbox_content_base` | `CSKF_DROPBOX_CONTENT_BASE` | `--dropbox-content-base` | 内容基址，末尾不带 `/`；拼接 `/2/files/download`、`/2/files/upload`、`/2/files/upload_session/*`；同样限制 `http` 仅限回环 |
| `<DROPBOX_REFRESH_TOKEN>`（本卡新增） | secret，无默认（JSON 示例留空） | `dropbox_refresh_token` | `CSKF_DROPBOX_REFRESH_TOKEN` | **不提供** | 测试应用 refresh token；空串视为未设置；只从环境变量或测试密钥库读取，不设默认宏；`--run` 必填，`--mock` 内存派生假值；日志固定写 `***` |
| `<APP_KEY>`（本卡新增） | string/secret，无默认（JSON 示例留空） | `app_key` | `CSKF_APP_KEY` | **不提供** | OAuth2 `client_id`（测试应用 app key）；只从环境变量或测试密钥库读取；`--run` 必填，`--mock` 内存派生 |
| `<APP_SECRET>`（本卡新增） | secret，无默认（JSON 示例留空） | `app_secret` | `CSKF_APP_SECRET` | **不提供** | OAuth2 `client_secret`（测试应用 app secret）；不设命令行与默认宏；`--run` 必填，`--mock` 内存派生 |
| `<INBOX_DIR>`（本卡新增） | string，默认 `/cskf-lab/inbox` | `inbox_dir` | `CSKF_INBOX_DIR` | `--inbox-dir` | App Folder 内任务目录；须以 `/` 开头、不含 `..` 与 `//`、长度 ≤260；允许 `""` 表示 App Folder 根直接放任务 |
| `<OUTBOX_DIR>`（本卡新增） | string，默认 `/cskf-lab/outbox` | `outbox_dir` | `CSKF_OUTBOX_DIR` | `--outbox-dir` | 结果上传暂存目录；格式同上，须与 `<DONE_DIR>` 不同 |
| `<DONE_DIR>`（本卡新增） | string，默认 `/cskf-lab/done` | `done_dir` | `CSKF_DONE_DIR` | `--done-dir` | `move_v2` 归档目录；格式同上，须与 `<OUTBOX_DIR>` 不同 |
| `<CURSOR_STATE>`（本卡新增） | path，默认 `./state/dropbox-cursor.json` | `cursor_state` | `CSKF_CURSOR_STATE` | `--cursor-state` | 持久化 `cursor`、`seen` 与 `last_task_id` 的 JSON 文件（≤1 MiB）；长度 ≤260、禁止 NUL 与 `..`；原子替换写入，权限 0600 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、无重复键与 `NaN/Infinity`；显式指定但不存在退出 1 |
| `<LOCAL_PORT>`（D02 2.6） | uint16，默认 `8080` | `local_port` | `CSKF_LOCAL_PORT` | `--local-port` | 仅 `--mock` 使用：自建 mock API/内容服务在 `127.0.0.1` 的监听端口；绑定冲突退出 4（`E_PERM`） |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于该级别的日志不输出；`api.call`、`list.page` 等高频事件为 `DEBUG` |

本卡自有命令行开关（不是 D02 占位符）：`--run`（向配置的 `<DROPBOX_API_BASE>`/`<DROPBOX_CONTENT_BASE>` 轮询，要求三个凭据齐全）、`--mock`（回环自建 mock + 真实 `requests` HTTP 客户端，跑通完整链路与异常分支）、`--selftest`（纯标准库离线内存自检，不导入 `requests`、不联网、不读写磁盘）；三种模式必须三选一，未指定时退出 1（`E_ARG`），防止误连远端。其余选项为 `--poll-interval <sec>`（空轮询休眠，0.2–60，默认 2.0）、`--max-polls <N>`（轮询轮次上限，默认 `--run` 为 0 表示持续轮询直到 Ctrl+C，`--mock` 为 3）、`--upload-threshold <bytes>`（小/大上传分界，默认 8 MiB，靶场可调低以触发 `upload_session`）、`--app-scopes <csv>`（声明测试应用的 scopes，用于启动前最小权限核对，默认三项最小集合）和 `--help`（退出 0）。

隔离靶场 `cskf.json` 示例（合法 JSON；三个凭据留空，运行时经 `CSKF_*` 环境变量注入）：

```json
{
  "dropbox_api_base": "http://127.0.0.1:8080",
  "dropbox_content_base": "http://127.0.0.1:8080",
  "dropbox_refresh_token": "",
  "app_key": "",
  "app_secret": "",
  "inbox_dir": "/cskf-lab/inbox",
  "outbox_dir": "/cskf-lab/outbox",
  "done_dir": "/cskf-lab/done",
  "cursor_state": "./state/dropbox-cursor.json",
  "local_port": 8080,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；凭据不写入 JSON，配置文件权限仅当前用户可读写，测试后删除，不提交入库。配置语法可用 `jq -e . cskf.json >/dev/null` 校验。
检测/噪声：读取本地配置不产生网络流量；若误把 refresh token 或 app secret 写进未入库的 JSON 落盘，磁盘文件审计、备份或 EDR 文件内容扫描可能看到明文，这也是推荐环境变量优先的原因。

任务文件格式（放入 `<INBOX_DIR>` 的 JSON 文件）：`{"task_id":"0f1e2d3c4b5a6978","command":"ping"}` 或 `{"task_id":"0f1e2d3c4b5a6978","command":"echo","text":"..."}`。`task_id` 为 16 位小写十六进制，可省略（省略时由文件路径 SHA-256 前 16 位派生）；`command` 仅允许 `ping` 或 `echo`，`text` 不超过 12000 字符；其他值生成 `status="rejected"` 记录并跳过，不执行任何系统命令。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增扩展字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（本程序固定 `dbxpoll`，回环 mock 固定 `mockdbx`）、`event`、`session_id`（空串）、`task_id`（任务上下文为 16 位小写十六进制，否则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。单条日志行 ≤4 KiB。主要事件：`config.load`、`config.loaded`、`token.refreshed`、`api.call`（DEBUG）、`api.rate_limited`、`api.auth_retry`、`list.page`、`cursor.invalid`、`cursor.rebuilt`、`path.rejected`、`task.missing`、`download.ok`、`hash.verified`、`task.recv`、`task.rejected`、`upload.ok`、`upload.session.ok`、`move.done`、`cursor.saved`、`poll.stop`、`selftest.ok`、`mock.done`、`fatal`。以下为虚构时间戳与示意数值的成功及异常日志片段（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"dbxpoll","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"mode=mock api=http://127.0.0.1:8080 content=http://127.0.0.1:8080 refresh_token=*** app_key=*** app_secret=***"}
{"ts":"2026-12-23T08:00:00.115Z","level":"INFO","component":"dbxpoll","event":"token.refreshed","session_id":"","task_id":"","rc":0,"msg":"oauth2/token ok expires_in=14400 scope_count=3"}
{"ts":"2026-12-23T08:00:00.160Z","level":"WARN","component":"dbxpoll","event":"api.auth_retry","session_id":"","task_id":"","rc":4,"msg":"HTTP 401 on list_folder; refresh once","err":"E_AUTH: HTTP 401 invalid_token"}
{"ts":"2026-12-23T08:00:00.310Z","level":"WARN","component":"dbxpoll","event":"api.rate_limited","session_id":"","task_id":"","rc":2,"msg":"HTTP 429 on list_folder/continue; sleep 1s","err":"E_RATE_LIMIT: Retry-After=1"}
{"ts":"2026-12-23T08:00:01.420Z","level":"WARN","component":"dbxpoll","event":"cursor.invalid","session_id":"","task_id":"","rc":3,"msg":"cursor expired; rebuild from full list","err":"E_VERIFY: invalid_cursor/expired"}
{"ts":"2026-12-23T08:00:01.900Z","level":"WARN","component":"dbxpoll","event":"task.missing","session_id":"","task_id":"","rc":1,"msg":"download skipped: path/not_found /cskf-lab/inbox/task-03.json","err":"E_NOT_FOUND: path/not_found"}
{"ts":"2026-12-23T08:00:01.940Z","level":"INFO","component":"dbxpoll","event":"download.ok","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"download ok path=/cskf-lab/inbox/task-01.json hash=9f86d081","bytes":68,"duration_ms":6}
{"ts":"2026-12-23T08:00:02.010Z","level":"INFO","component":"dbxpoll","event":"upload.session.ok","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"upload_session finish ok path=/cskf-lab/outbox/0f1e2d3c4b5a6978.json","bytes":6120}
{"ts":"2026-12-23T08:00:02.050Z","level":"INFO","component":"dbxpoll","event":"move.done","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"move_v2 ok /cskf-lab/outbox/0f1e2d3c4b5a6978.json -> /cskf-lab/done/0f1e2d3c4b5a6978.json"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，用完删除，不提交入库；可用 `jq -c .` 逐行校验。上例时间戳、字节数与摘要前 8 位均为示意值，配置 `log_level=DEBUG` 时还会看到 `api.call`、`list.page` 等详细事件。
检测/噪声：本卡 JSONL 是进程自产记录而非 Dropbox 侧遥测；任何一行都不含 refresh token、access token、`Authorization` 头或任务正文。自产日志正常不代表外部链路未被记录——出口代理、DNS 与 Dropbox 审计日志仍各自留有记录。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--mock` 跑完场景且 mock 不变量成立；`--run` 达到 `--max-polls` 或运行中收到 Ctrl+C（已持久化 cursor 保留） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未三选运行模式或同时给出多个模式；未知参数或缺值；误传 `--dropbox-refresh-token`/`--app-key`/`--app-secret`（提示改用环境变量）；`--run` 缺少凭据；URL/目录/`<CURSOR_STATE>`/`log_level`/`local_port`/`poll_interval`/`upload_threshold` 格式或范围非法；声明了禁用 scope；显式 `--config` 不存在；配置 `<INBOX_DIR>` 与 `<OUTBOX_DIR>`/`<DONE_DIR>` 越界或 `<OUTBOX_DIR> == <DONE_DIR>` |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 网络断开、DNS 失败、TLS 校验失败、请求超时经连续 8 次指数退避仍失败（`E_NET`/`E_TIMEOUT`）；连续 30 轮 429 未恢复或单次 `Retry-After` 超过 3600 秒（`E_RATE_LIMIT`）；服务端持续 5xx（`E_INTERNAL`）；未预期异常兜底（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | 配置或 `<CURSOR_STATE>` JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB（`E_JSON`）；环境变量数值解析失败、字段类型不符（`E_VERIFY`）；`content_hash` 或上传结果摘要不符、任务 JSON 非法/字段越界（`E_VERIFY`）；`--selftest` 或 `--mock` 断言失败（`E_VERIFY`）；`invalid_cursor` 触发重建后仍无法列举（`E_VERIFY`） |
| 4 | `E_AUTH` / `E_PERM` | 401 刷新一次后仍 401 或 `/oauth2/token` 拒绝 refresh token（`E_AUTH`）；403 禁止访问或应用缺少所需 scope（`E_PERM`）；配置文件/`<CURSOR_STATE>` 读写 `PermissionError`、`--mock` 回环端口绑定失败（`E_PERM`） |

构建：`python3 -m py_compile dropbox_poll.py`（Python 3.11+；`py_compile` 仅用标准库即可检查全部 13 段拼合后的语法，不要求本机已装 `requests`；会在 `__pycache__/` 生成 `.pyc`，用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile dropbox_poll.py`）。

校验：`python3 dropbox_poll.py --selftest`（Python 3.11+ 纯标准库离线自检：不导入 `requests`、不打开套接字、不读写磁盘文件、不需要凭据；预期 `stdout` 输出 `self-check ok`、`stderr` 有 `selftest.ok` 且不含凭据原文、退出码 0；本卡未在编写环境运行，证据状态为 `文档核对`）。另可用回环实验观察真实 HTTP 栈：先执行 `python3 -m pip install "requests>=2.32,<3"`，再执行 `python3 dropbox_poll.py --mock --log-level DEBUG`（仅连 `127.0.0.1`，运行后按「清理与回滚」删除生成的 state 目录）。

## 代码单元

源码按职责分为 13 段，文件名 `dropbox_poll.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行标注「第 n/13 段」的 `#` 注释即可，作为普通 Python 注释保留也同样可运行）即得完整单文件程序；所有段边界都落在函数或类定义边界，同一函数不跨块。

### 1. 文件头、导入、常量与受控错误类型

本段给出模块说明、顶层标准库导入、D02 退出码、Dropbox API 参数边界、最小 scope 集合以及 `CardError`/`ApiError` 两个异常类型。顶层不导入 `requests`，保证 `--selftest` 在只装 Python 3.11+ 的离线机器上可运行；`ApiError` 携带 HTTP 状态、`error_summary` 与 `Retry-After`，供上层区分 401、429、`invalid_cursor` 与 `path/not_found`。

以下为 `dropbox_poll.py` 第 1/13 段，内容从文件头到两个异常类结束。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# dropbox_poll.py 第 1/13 段：文件头、导入、常量与受控错误类型
"""Dropbox 文件轮询通道（R-C2X-119，仅隔离靶场教学）。

模式：--selftest 纯标准库内存自检（不联网、不写文件、不导入 requests）；
      --mock 在 127.0.0.1 启动自建 mock Dropbox API/内容服务跑通全链路；
      --run 向配置的 <DROPBOX_API_BASE>/<DROPBOX_CONTENT_BASE> 轮询。
凭据只从 CSKF_* 环境变量或未入库 JSON 读取；任务只做 ping/echo 教学回执。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

# D02 第 5.1 节进程退出码与日志 rc 分类值：0 成功、1 参数、2 网络、3 校验、4 权限。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
COMPONENT = "dbxpoll"          # 本程序 JSONL 固定 component 值
MOCK_COMPONENT = "mockdbx"     # 回环 mock 侧 JSONL 固定 component 值
USER_AGENT = "cskf-dropbox-lab/1.0"
# App Folder 测试应用的最小 scopes；配置中出现集合外权限时启动前拒绝。
ALLOWED_SCOPES = frozenset({"files.content.read", "files.content.write", "files.metadata.read"})
FORBIDDEN_SCOPE_PREFIXES = ("account_info.", "sharing.", "files.permanent_delete")
MAX_CONFIG_BYTES = 1048576     # D02 配置文件与状态文件读取上限 1 MiB
MAX_LIST_LIMIT = 100           # list_folder 每页上限，与清单约定一致
MAX_SINGLE_UPLOAD = 8 * 1024 * 1024  # 靶场默认上传分界，低于 Dropbox 的 150 MiB 单请求上限
UPLOAD_CHUNK = 2 * 1024 * 1024       # upload_session 每片大小
MAX_TASK_BYTES = 1024 * 1024         # 单个任务文件上限，防超大输入
MAX_RESULT_BYTES = 16 * 1024 * 1024  # 单个回执上限，触发大文件会话路径
MAX_SEEN = 500                 # 状态文件中保留的已处理任务哈希数量
MAX_BACKOFF_SEC = 3600         # 单次 Retry-After 退避安全上限
MAX_429_STREAK = 30            # 连续 429 上限，超之退出
MAX_NET_STREAK = 8             # 连续网络/5xx 退避上限，超之退出
TOKEN_EXPIRY_MARGIN = 60       # access token 提前刷新余量（秒）
TASK_ID_RE = re.compile(r"^[0-9a-f]{16}$")
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


class CardError(Exception):
    """受控错误：code 为 D02 退出码（0–4），short 为 E_* 短码，detail 写入 fatal 的 err。"""

    def __init__(self, code: int, short: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


class ApiError(CardError):
    """Dropbox API 非 2xx 响应：保留 status/error_summary/retry_after 供分支判定。"""

    def __init__(self, status: int, short: str, summary: str, retry_after: float = 0.0):
        # 复用 CardError 的退出码分类，detail 只放脱敏后的 error_summary。
        super().__init__(code_from_status(status), short, summary[:256])
        self.status = status
        self.error_summary = summary[:256]
        self.retry_after = retry_after


def code_from_status(status: int) -> int:
    """把 HTTP 状态码映射到 D02 退出码分类；输入状态码，返回 1–4。"""
    if status == 401:
        return EXIT_PERM
    if status == 403:
        return EXIT_PERM
    if status == 404:
        return EXIT_ARG
    if status == 429 or status >= 500:
        return EXIT_NET
    return EXIT_VERIFY
```
条件：见卡头前提；本段只做标准库导入与常量/异常声明，不导入第三方包，不访问文件或网络。
检测/噪声：无独立行为，随主流程（配置合并、令牌刷新与各 API 分支）触发；异常类本身不产生日志。

### 2. 四层配置合并、参数解析与校验

本段定义 `Config` 数据类与 `parse_args`、`load_config`、`validate_config` 三个函数：先手工解析命令行（避免 `argparse` 的退出码 2 与 D02 冲突），再按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」合并，最后校验基址、目录、凭据与 scopes。三个凭据不设命令行选项，防止进入进程命令行；严格 JSON 读取函数 `read_strict_json` 放在第 3 段与日志/落盘工具同段。

以下为 `dropbox_poll.py` 第 2/13 段，内容到 `validate_config` 结束。

```python
@dataclass
class Config:
    """合并后的运行配置；凭据字段仅在内存中存在，日志层固定脱敏。"""
    dropbox_api_base: str = "http://127.0.0.1:8080"
    dropbox_content_base: str = "http://127.0.0.1:8080"
    dropbox_refresh_token: str = ""
    app_key: str = ""
    app_secret: str = ""
    inbox_dir: str = "/cskf-lab/inbox"
    outbox_dir: str = "/cskf-lab/outbox"
    done_dir: str = "/cskf-lab/done"
    cursor_state: str = "./state/dropbox-cursor.json"
    local_port: int = 8080
    log_level: str = "INFO"
    app_scopes: list[str] = field(default_factory=lambda: sorted(ALLOWED_SCOPES))
    upload_threshold: int = MAX_SINGLE_UPLOAD
    poll_interval: float = 2.0
    max_polls: int = 0
    config_path: str = "./cskf.json"
    explicit_config: bool = False
    mode: str = ""


def parse_args(argv: list[str]) -> Config:
    """逐项解析命令行；输入 argv（不含程序名），返回 Config；缺值、未知参数或非法数值抛 E_ARG。"""
    cfg = Config()
    # 字符串/数值选项表：命令行名 -> (Config 字段名, 转换函数)
    options: dict[str, tuple[str, Callable[[str], Any]]] = {
        "--dropbox-api-base": ("dropbox_api_base", str),
        "--dropbox-content-base": ("dropbox_content_base", str),
        "--inbox-dir": ("inbox_dir", str),
        "--outbox-dir": ("outbox_dir", str),
        "--done-dir": ("done_dir", str),
        "--cursor-state": ("cursor_state", str),
        "--config": ("config_path", str),
        "--local-port": ("local_port", lambda v: int(v, 10)),
        "--log-level": ("log_level", str),
        "--poll-interval": ("poll_interval", float),
        "--max-polls": ("max_polls", lambda v: int(v, 10)),
        "--upload-threshold": ("upload_threshold", lambda v: int(v, 10)),
        "--app-scopes": ("app_scopes", lambda v: [s.strip() for s in v.split(",") if s.strip()]),
    }
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--help":
            # 帮助路径不读取配置、不连网络，直接以 0 退出。
            sys.stdout.write("dropbox_poll.py [--selftest|--mock|--run] [--config FILE] [--log-level LEVEL]\n")
            raise SystemExit(EXIT_OK)
        if arg in ("--selftest", "--mock", "--run"):
            # 三种模式必须三选一，重复指定由 validate_config 拒绝。
            cfg.mode = arg[2:]
        elif arg in options:
            if i + 1 >= len(argv):
                raise CardError(EXIT_ARG, "E_ARG", f"{arg} requires a value")
            field_name, conv = options[arg]
            raw = argv[i + 1]
            try:
                setattr(cfg, field_name, conv(raw))
            except ValueError as exc:
                # 数值转换失败归类型/语法错误，按 D02 归 E_ARG(1) 保持命令行层一致。
                raise CardError(EXIT_ARG, "E_ARG", f"{arg} invalid value") from exc
            if arg == "--config":
                cfg.explicit_config = True
            i += 1
        elif arg in ("--dropbox-refresh-token", "--app-key", "--app-secret"):
            # 凭据显式禁止出现在命令行，避免进程列表和审计命令行泄漏。
            raise CardError(EXIT_ARG, "E_ARG", f"{arg} forbidden; use CSKF_* env or key vault")
        else:
            raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {arg}")
        i += 1
    return cfg


def load_config(cfg: Config) -> Config:
    """按四层优先级合并配置：命令行 > CSKF_* > JSON 文件 > 默认常量；返回最终 Config。"""
    env_cfg = os.environ.get("CSKF_CONFIG", "").strip()
    if env_cfg:
        # 环境变量指定的配置文件同样视为显式，缺失时按 E_ARG 退出。
        if not cfg.explicit_config:
            cfg.config_path, cfg.explicit_config = env_cfg, True
    try:
        with open(cfg.config_path, "rb") as fh:
            doc = read_strict_json(fh.read(), "config")
    except FileNotFoundError:
        if cfg.explicit_config:
            raise CardError(EXIT_ARG, "E_ARG", "explicit --config not found")
        doc = {}  # 默认路径不存在时跳过文件层，继续合并环境变量与默认值。
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "config read denied") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_NET", "config open failed") from exc
    # JSON 字段层：未知字段忽略，仅在 WARN 记数量，不打印键名与值。
    known = {"dropbox_api_base", "dropbox_content_base", "dropbox_refresh_token", "app_key",
             "app_secret", "inbox_dir", "outbox_dir", "done_dir", "cursor_state", "local_port",
             "log_level", "app_scopes", "upload_threshold", "poll_interval", "max_polls"}
    for key in set(doc) - known:
        sys.stderr.write(f"WARN unknown config field count={len(set(doc) - known)}\n")
        break
    for key in known & set(doc):
        # 命令行已显式给出的字段不被 JSON 覆盖，保留最高优先级。
        if getattr(cfg, key) != getattr(Config(), key):
            continue
        setattr(cfg, key, doc[key])
    # 环境变量层：优先级高于 JSON，只覆盖已声明的 CSKF_* 名称。
    for key in known:
        env_val = os.environ.get("CSKF_" + key.upper())
        if not env_val:
            continue
        default = getattr(Config(), key)
        if isinstance(default, int):
            try:
                setattr(cfg, key, int(env_val, 10))
            except ValueError as exc:
                raise CardError(EXIT_VERIFY, "E_VERIFY", f"CSKF_{key.upper()} not integer") from exc
        elif isinstance(default, float):
            try:
                setattr(cfg, key, float(env_val))
            except ValueError as exc:
                raise CardError(EXIT_VERIFY, "E_VERIFY", f"CSKF_{key.upper()} not number") from exc
        elif isinstance(default, list):
            setattr(cfg, key, [s.strip() for s in env_val.split(",") if s.strip()])
        else:
            setattr(cfg, key, env_val)
    return validate_config(cfg)


def validate_config(cfg: Config) -> Config:
    """校验最终配置的类型、URL、路径、凭据与 scopes；非法值抛 E_ARG 或 E_VERIFY。"""
    if cfg.mode not in ("selftest", "mock", "run"):
        raise CardError(EXIT_ARG, "E_ARG", "choose exactly one of --selftest/--mock/--run")
    if cfg.log_level not in LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR")
    for key in ("dropbox_api_base", "dropbox_content_base"):
        url = getattr(cfg, key)
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower()
        if (parts.scheme not in ("http", "https") or not host or parts.username or parts.password
                or parts.query or parts.fragment or url.endswith("/") or len(url) > 512):
            raise CardError(EXIT_ARG, "E_ARG", f"{key} invalid URL")
        if parts.scheme == "http" and host not in LOOPBACK_HOSTS:
            raise CardError(EXIT_ARG, "E_ARG", f"{key} requires https for non-loopback host")
    if not isinstance(cfg.local_port, int) or not 1 <= cfg.local_port <= 65535:
        raise CardError(EXIT_ARG, "E_ARG", "local_port must be 1..65535")
    if not isinstance(cfg.upload_threshold, int) or not 1024 <= cfg.upload_threshold <= MAX_SINGLE_UPLOAD:
        raise CardError(EXIT_ARG, "E_ARG", "upload_threshold out of range")
    if not isinstance(cfg.poll_interval, (int, float)) or not 0.2 <= cfg.poll_interval <= 60:
        raise CardError(EXIT_ARG, "E_ARG", "poll_interval must be 0.2..60")
    if not isinstance(cfg.max_polls, int) or cfg.max_polls < 0:
        raise CardError(EXIT_ARG, "E_ARG", "max_polls must be >= 0")
    for key in ("inbox_dir", "outbox_dir", "done_dir"):
        val = getattr(cfg, key)
        if not isinstance(val, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be string")
        safe_app_folder_path(val, allow_empty=(key == "inbox_dir"))
    if cfg.outbox_dir == cfg.done_dir:
        raise CardError(EXIT_ARG, "E_ARG", "outbox_dir and done_dir must differ")
    if not isinstance(cfg.cursor_state, str) or len(cfg.cursor_state) > 260 or "\x00" in cfg.cursor_state:
        raise CardError(EXIT_ARG, "E_ARG", "cursor_state invalid path")
    if ".." in cfg.cursor_state.replace("\\", "/").split("/"):
        raise CardError(EXIT_ARG, "E_ARG", "cursor_state must not contain ..")
    if not isinstance(cfg.app_scopes, list) or not all(isinstance(s, str) for s in cfg.app_scopes):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "app_scopes must be string list")
    # 最小权限检查：禁用 scope 一律拒绝，集合外 scope 也不允许运行。
    for scope in cfg.app_scopes:
        if scope.startswith(FORBIDDEN_SCOPE_PREFIXES) or scope not in ALLOWED_SCOPES:
            raise CardError(EXIT_ARG, "E_ARG", f"forbidden app scope: {scope}")
    for key in ("dropbox_refresh_token", "app_key", "app_secret"):
        if not isinstance(getattr(cfg, key), str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} must be string")
    if cfg.mode == "run" and not all(getattr(cfg, k) for k in
                                     ("dropbox_refresh_token", "app_key", "app_secret")):
        # 真实模式必须注入三项凭据；mock 模式在内存中派生假值。
        raise CardError(EXIT_ARG, "E_ARG", "--run requires refresh token, app key and app secret")
    return cfg
```
条件：见卡头前提；`load_config` 需要配置文件路径可读（默认路径不存在可跳过），`safe_app_folder_path` 由第 5 段提供。
检测/噪声：配置读取与校验无独立网络行为；若误在 JSON 中填明文凭据，磁盘审计可见明文，但本卡 `config.loaded` 日志只写 `***` 与合并后的非机密项。

### 3. 时间戳、脱敏、JSON Lines 日志与原子落盘

本段实现 D02 第 4 节 JSON Lines 日志、凭据脱敏、严格 JSON 读取与状态文件原子写入：`read_strict_json` 统一拒绝重复键与 `NaN/Infinity`，`emit_log` 按级别过滤并二次替换已知凭据与 `sl.*` 形态的 access token，`atomic_write_json` 用同目录临时文件 + `fsync` + `os.replace` 保证 `<CURSOR_STATE>` 不写半截。

以下为 `dropbox_poll.py` 第 3/13 段，内容到 `atomic_write_json` 结束。

```python
active_config = Config()  # 全局当前配置，供 emit_log 读取 log_level；在 main 中覆盖为最终值。


def read_strict_json(raw: bytes, label: str) -> dict[str, Any]:
    """解析 UTF-8 无 BOM 的严格 JSON 对象；拒绝重复键、NaN/Infinity、超 1 MiB 与尾随内容。"""
    if not raw or len(raw) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", f"{label}: empty or over 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", f"{label}: UTF-8 BOM forbidden")
    try:
        text = raw.decode("utf-8")

        def no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            # object_pairs_hook 检测重复键，RFC 8259 允许但安全配置不接受。
            out: dict[str, Any] = {}
            for key, val in pairs:
                if key in out:
                    raise ValueError("duplicate key")
                out[key] = val
            return out

        def no_const(token: str) -> Any:
            raise ValueError(f"non-JSON constant {token}")

        obj = json.loads(text, object_pairs_hook=no_dup, parse_constant=no_const)
    except (UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"{label}: invalid JSON") from exc
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", f"{label}: top-level must be object")
    return obj


def utc_now() -> str:
    """生成 RFC 3339 UTC 毫秒时间戳（带 Z）；输入系统时钟，返回字符串，无失败分支。"""
    now = time.time()
    ms = int(now * 1000)
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now)) + f".{ms % 1000:03d}Z"


def mask_secrets(text: str, secrets_list: list[str] | None = None) -> str:
    """脱敏日志文本中的凭据与短期 access token；输入原文与已知机密列表，返回替换后文本。"""
    out = text
    # 先替换已知 refresh token、app key/secret 与内存中的 access token（长串优先）。
    for secret in sorted(set(s for s in (secrets_list or []) if s), key=len, reverse=True):
        out = out.replace(secret, "***")
    # 再兜底遮蔽 Dropbox 短期 access token 常见形态 sl.<随机串>。
    return re.sub(r"sl\.[A-Za-z0-9_-]{8,}", "sl.***", out)


def json_text(value: str, limit: int = 256) -> str:
    """把文本压成单行 JSON 字符串内容：转义控制字符与引号并限长；输入任意字符串，返回可嵌入文本。"""
    clean = "".join(ch if ch >= " " else " " for ch in value)[:limit]
    return clean.replace("\\", "\\\\").replace('"', '\\"')


def emit_log(level: str, event: str, rc: int, msg: str, *, err: str | None = None,
             bytes_: int | None = None, duration_ms: int | None = None,
             component: str = COMPONENT, task_id: str = "",
             secrets_list: list[str] | None = None) -> None:
    """按 D02 第 4 节向 stderr 写一行 JSON Lines；低于当前级别的消息直接丢弃，无返回值。"""
    if LEVELS.get(level, 1) < LEVELS.get(active_config.log_level, 1):
        return
    # 固定字段每行必出；session_id 恒空串，task_id 仅在任务上下文填写。
    parts = [f'"ts":"{utc_now()}"', f'"level":"{level}"', f'"component":"{component}"',
             f'"event":"{event}"', '"session_id":""', f'"task_id":"{task_id}"',
             f'"rc":{rc}', f'"msg":"{json_text(mask_secrets(msg, secrets_list))}"']
    if err is not None:
        parts.append(f'"err":"{json_text(mask_secrets(err, secrets_list))}"')
    if bytes_ is not None:
        parts.append(f'"bytes":{int(bytes_)}')
    if duration_ms is not None:
        parts.append(f'"duration_ms":{int(duration_ms)}')
    sys.stderr.write("{" + ",".join(parts) + "}\n")
    sys.stderr.flush()


def atomic_write_json(path: str, obj: dict[str, Any], secrets_list: list[str] | None = None) -> None:
    """原子写入 JSON 状态文件；输入路径与可序列化对象，覆盖写；失败抛 E_PERM/E_NET。"""
    parent = os.path.dirname(os.path.abspath(path)) or "."
    try:
        os.makedirs(parent, exist_ok=True)
        # 同目录临时文件确保 os.replace 在同一文件系统内原子完成。
        fd, tmp = tempfile.mkstemp(prefix=".dbx-state-", dir=parent)
        try:
            os.chmod(tmp, 0o600)  # 状态文件只当前用户可读写；os.chmod 跨平台可用。
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
                fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
        except BaseException:
            # 异常时清理临时文件，避免残留半截状态。
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "state write denied") from exc
    except OSError as exc:
        raise CardError(EXIT_NET, "E_NET", "state write failed") from exc
```
条件：见卡头前提；`emit_log` 依赖全局 `active_config`（在 `main` 初始化），`atomic_write_json` 需要对 `<CURSOR_STATE>` 父目录的写权限。
检测/噪声：状态文件写入对应 Sysmon 11（FileCreate）与 Linux auditd `openat`/`rename`；日志仅含阶段、路径与长度，不含凭据或载荷正文。

### 4. HTTP 传输层与 OAuth2 令牌缓存

本段实现 `RequestsTransport`：延迟导入 `requests`，用 `Session` 复用连接、禁用自动重定向与环境变量代理；在 `refresh_access_token` 中提交表单换取短期 access token 并缓存过期时间；在 `call` 中统一处理 401 刷新一次、429 读 `Retry-After` 退避，以及 4xx/5xx/网络异常到 D02 短码的映射。

以下为 `dropbox_poll.py` 第 4/13 段，内容到 `RequestsTransport.call` 结束。

```python
class RequestsTransport:
    """Dropbox API/内容域 HTTP 客户端；凭据只保存在内存，异常与日志均脱敏。"""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.session: Any = None
        self.access_token = ""
        self.expires_at = 0.0
        # 供 emit_log 替换的机密串集合；调用方可能在运行时追加刷新得到的 access token。
        self.secrets = [cfg.dropbox_refresh_token, cfg.app_key, cfg.app_secret]

    def _ensure_session(self) -> None:
        """延迟导入 requests 并创建 Session；缺少依赖或导入失败抛 E_VERIFY(3)。"""
        if self.session is not None:
            return
        try:
            import requests  # 仅 --run/--mock 导入，--selftest 不依赖此包。
        except ImportError as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "requests>=2.32,<3 required") from exc
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        # 禁用环境代理与自动重定向：避免凭据请求被代理静默接管或重定向到第三方主机。
        self.session.trust_env = False
        self.session.max_redirects = 0

    def refresh_access_token(self) -> str:
        """POST /oauth2/token 用 refresh_token 换短期 access token；失败按 401/429/其他归类抛出。"""
        self._ensure_session()
        form = {"grant_type": "refresh_token", "client_id": self.cfg.app_key,
                "client_secret": self.cfg.app_secret, "refresh_token": self.cfg.dropbox_refresh_token}
        started = time.monotonic()
        resp = self.session.post(self.cfg.dropbox_api_base + "/oauth2/token",
                                 data=form, timeout=(10, 30), allow_redirects=False)
        duration = int((time.monotonic() - started) * 1000)
        if resp.status_code == 429:
            # 令牌端点同样遵循 429 与 Retry-After；客户端只记录一次退避事件，由上层循环处理。
            delay = parse_retry_after(resp.headers.get("Retry-After"))
            emit_log("WARN", "api.rate_limited", EXIT_NET,
                     f"HTTP 429 on oauth2/token; sleep {delay:.0f}s",
                     err="E_RATE_LIMIT: Retry-After", duration_ms=duration,
                     secrets_list=self.secrets)
            raise ApiError(429, "E_RATE_LIMIT", "429 on oauth2/token", delay)
        if resp.status_code != 200:
            # 令牌端点 400/401（invalid_grant）统一按鉴权失败 E_AUTH(4) 处理；
            # 403 按 E_PERM(4)，5xx 按 E_INTERNAL(2)，其余按状态码映射。
            short = ("E_AUTH" if resp.status_code in (400, 401)
                     else status_short_code(resp.status_code, ""))
            code = EXIT_PERM if resp.status_code in (400, 401, 403) else code_from_status(resp.status_code)
            emit_log("ERROR", "fatal", code,
                     f"oauth2/token failed status={resp.status_code}",
                     err=f"{short}: token endpoint rejected", secrets_list=self.secrets)
            raise CardError(code, short, "oauth2/token rejected")
        try:
            doc = resp.json()
            token, expires_in = doc["access_token"], int(doc.get("expires_in", 14400))
        except (ValueError, KeyError, TypeError) as exc:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "oauth2/token response invalid") from exc
        # 提前 TOKEN_EXPIRY_MARGIN 秒过期，避免请求发出瞬间到期。
        self.access_token = token
        self.expires_at = time.time() + max(expires_in - TOKEN_EXPIRY_MARGIN, 1)
        if token not in self.secrets:
            self.secrets.append(token)
        emit_log("INFO", "token.refreshed", EXIT_OK,
                 f"oauth2/token ok expires_in={expires_in} scope_count={len(self.cfg.app_scopes)}",
                 duration_ms=duration, secrets_list=self.secrets)
        return token

    def call(self, base: str, path: str, *, json_body: dict[str, Any] | None = None,
             data: bytes | None = None, headers: dict[str, str] | None = None,
             retry_auth: bool = True) -> Any:
        """向 base+path 发 POST；输入 JSON 体或原始字节与附加头，返回 requests.Response。"""
        self._ensure_session()
        if not self.access_token or time.time() >= self.expires_at:
            self.refresh_access_token()
        hdrs = {"Authorization": "Bearer " + self.access_token}
        if json_body is not None:
            hdrs["Content-Type"] = "application/json"
        if headers:
            hdrs.update(headers)
        started = time.monotonic()
        try:
            resp = self.session.post(base + path, json=json_body, data=data,
                                     headers=hdrs, timeout=(10, 60), allow_redirects=False)
        except Exception as exc:
            # 不拼接 str(exc)：requests 异常文本可能含有带凭据的完整 URL。
            emit_log("WARN", "api.call", EXIT_NET, f"network error on {path}: {type(exc).__name__}",
                     err="E_NET: transport failure", secrets_list=self.secrets)
            raise CardError(EXIT_NET, "E_NET", f"transport error on {path}") from exc
        duration = int((time.monotonic() - started) * 1000)
        emit_log("DEBUG", "api.call", EXIT_OK, f"POST {path} status={resp.status_code}",
                 bytes_=len(resp.content), duration_ms=duration, secrets_list=self.secrets)
        if resp.status_code == 401 and retry_auth:
            # 401 只刷新一次并重放同一请求；再次 401 直接判鉴权失败，防止重试风暴。
            emit_log("WARN", "api.auth_retry", EXIT_PERM,
                     f"HTTP 401 on {path}; refresh once", err="E_AUTH: HTTP 401 invalid_token",
                     secrets_list=self.secrets)
            self.access_token = ""
            self.refresh_access_token()
            return self.call(base, path, json_body=json_body, data=data,
                             headers=headers, retry_auth=False)
        if resp.status_code == 401:
            raise CardError(EXIT_PERM, "E_AUTH", "HTTP 401 after one refresh")
        if resp.status_code == 429:
            delay = parse_retry_after(resp.headers.get("Retry-After"))
            emit_log("WARN", "api.rate_limited", EXIT_NET,
                     f"HTTP 429 on {path}; sleep {delay:.0f}s",
                     err="E_RATE_LIMIT: Retry-After", duration_ms=duration,
                     secrets_list=self.secrets)
            raise ApiError(429, "E_RATE_LIMIT", "429 Too Many Requests", delay)
        if resp.status_code >= 200 and resp.status_code < 300:
            return resp
        # 非 2xx：解析 Dropbox 的 error_summary，保留给调用方判定 invalid_cursor/path/not_found。
        summary = extract_error_summary(resp)
        short = status_short_code(resp.status_code, summary)
        raise ApiError(resp.status_code, short, summary)


def parse_retry_after(raw: str | None) -> float:
    """解析 Retry-After 十进制秒数；非法或缺失回退 5 秒，封顶 3600 秒。"""
    try:
        return min(max(float(raw.strip()), 0.0), MAX_BACKOFF_SEC) if raw else 5.0
    except ValueError:
        return 5.0


def extract_error_summary(resp: Any) -> str:
    """从非 2xx 响应体提取 error_summary 或 error 文本；响应非 JSON 时返回状态码短句。"""
    try:
        doc = resp.json()
        if isinstance(doc, dict):
            return str(doc.get("error_summary") or doc.get("error") or "request failed")
    except ValueError:
        pass
    return f"HTTP {resp.status_code}"


def status_short_code(status: int, summary: str) -> str:
    """按状态码与 error_summary 映射 D02 短码；不新增短码，仅复用公共约定表。"""
    if status == 403:
        return "E_PERM"
    if status == 404:
        return "E_NOT_FOUND"
    if status == 401:
        return "E_AUTH"
    if status >= 500:
        return "E_INTERNAL"
    if status == 400 and "invalid_cursor" in summary:
        return "E_VERIFY"
    return "E_ARG" if status == 400 else "E_VERIFY"
```
条件：见卡头前提；`call` 需要 `requests` 2.32+，非回环基址须为 `https` 且证书受信任（不做 `verify=False` 降级）；`--selftest` 不调用本段网络代码。
检测/噪声：真实出站出现 `POST /oauth2/token` 与带 `Authorization: Bearer` 的 API/内容请求；401 触发令牌刷新重放、429 触发静默退避窗口；日志 `api.call`（DEBUG）只记方法名与状态码，不含 token 或完整 URL。

### 5. 路径边界、目录列举与 cursor 失效重建

本段实现 `safe_app_folder_path`（拒绝 `..`、控制字符与越出允许目录的路径）、`list_folder_page`（`list_folder` 与 `list_folder/continue` 分页）以及 `load_state`/`save_state`/`collect_inbox_entries`。遇到 `invalid_cursor` 时按全量扫描重建 cursor，并借 `seen` 哈希去重避免重复执行旧任务。

以下为 `dropbox_poll.py` 第 5/13 段，内容到 `collect_inbox_entries` 结束。

```python
def safe_app_folder_path(raw: str, *, allow_empty: bool = False,
                         allowed_dirs: tuple[str, ...] = ()) -> str:
    """规范化并校验 App Folder 内路径；输入原始路径，返回带前导 / 或空串；越界抛 E_VERIFY。"""
    if not isinstance(raw, str) or "\x00" in raw or any(ord(c) < 32 for c in raw):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "path contains control character")
    path = raw.strip().lower()
    if path in ("", "/"):
        if allow_empty:
            return ""
        raise CardError(EXIT_VERIFY, "E_VERIFY", "empty path not permitted here")
    if not path.startswith("/") or "//" in path or path.endswith("/"):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "path must be absolute without trailing slash")
    if len(path) > 260:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "path too long")
    segments = path.split("/")[1:]
    if any(seg in ("", ".", "..") for seg in segments):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "path contains invalid segment")
    # 有白名单时要求路径恰好等于某个允许目录或位于其内部，阻断 App Folder 外访问尝试。
    if allowed_dirs:
        ok = any(path == d or path.startswith(d.rstrip("/") + "/")
                 for d in allowed_dirs if d and d.startswith("/"))
        if not ok:
            raise CardError(EXIT_VERIFY, "E_VERIFY", "path outside configured directories")
    return path


def load_state(cfg: Config) -> dict[str, Any]:
    """读取 <CURSOR_STATE>；文件不存在返回空状态，损坏时退出 3，绝不静默归零重放。"""
    try:
        with open(cfg.cursor_state, "rb") as fh:
            doc = read_strict_json(fh.read(), "cursor_state")
    except FileNotFoundError:
        return {"cursor": "", "seen": [], "last_task_id": ""}
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", "cursor_state read denied") from exc
    cursor, seen, last = doc.get("cursor", ""), doc.get("seen", []), doc.get("last_task_id", "")
    if not isinstance(cursor, str) or not isinstance(seen, list) or not isinstance(last, str):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "cursor_state field types invalid")
    if not all(isinstance(h, str) and re.fullmatch(r"[0-9a-f]{64}", h) for h in seen):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "cursor_state seen contains invalid hash")
    return {"cursor": cursor, "seen": seen[-MAX_SEEN:], "last_task_id": last}


def save_state(cfg: Config, state: dict[str, Any]) -> None:
    """原子持久化 cursor/seen/last_task_id；输入状态字典，无返回值。"""
    atomic_write_json(cfg.cursor_state, state, [cfg.dropbox_refresh_token, cfg.app_key, cfg.app_secret])
    emit_log("INFO", "cursor.saved", EXIT_OK,
             f"state saved cursor_len={len(state.get('cursor', ''))} seen={len(state.get('seen', []))}")


def list_folder_page(client: RequestsTransport, path: str,
                     cursor: str | None = None) -> dict[str, Any]:
    """列举一页目录：cursor 为空走 /2/files/list_folder，否则走 /2/files/list_folder/continue。"""
    if cursor:
        resp = client.call(client.cfg.dropbox_api_base, "/2/files/list_folder/continue",
                           json_body={"cursor": cursor})
    else:
        # 固定 recursive=false、include_deleted=false、limit=100，仅列当前目录的实时文件。
        resp = client.call(client.cfg.dropbox_api_base, "/2/files/list_folder",
                           json_body={"path": path, "recursive": False,
                                      "include_deleted": False, "limit": MAX_LIST_LIMIT})
    try:
        doc = resp.json()
        entries, next_cursor, has_more = doc["entries"], doc["cursor"], bool(doc["has_more"])
    except (ValueError, KeyError) as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "list_folder response invalid") from exc
    if not isinstance(entries, list) or not isinstance(next_cursor, str):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "list_folder fields invalid")
    emit_log("DEBUG", "list.page", EXIT_OK,
             f"path={path or '/'} entries={len(entries)} has_more={int(has_more)} "
             f"cursor_len={len(next_cursor)}")
    return {"entries": entries, "cursor": next_cursor, "has_more": has_more}


def full_scan_inbox(client: RequestsTransport, cfg: Config) -> tuple[list[dict[str, Any]], str]:
    """从 path=<INBOX_DIR> 全量翻页列目录；返回 (条目列表, 末页 cursor)。"""
    entries: list[dict[str, Any]] = []
    page = list_folder_page(client, cfg.inbox_dir)
    entries.extend(page["entries"])
    # has_more 为真时必须翻完所有页，否则后续任务会被永久漏掉。
    while page["has_more"]:
        page = list_folder_page(client, cfg.inbox_dir, page["cursor"])
        entries.extend(page["entries"])
    return entries, page["cursor"]


def collect_inbox_entries(client: RequestsTransport, cfg: Config,
                          state: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    """按本地 cursor 增量列举任务；cursor 失效时记 WARN 并全量重建，返回 (条目, cursor)。"""
    cursor = state.get("cursor", "")
    if not cursor:
        # 首次运行先用 path="" 核对 App Folder 根目录（含目录条目），再全量列 <INBOX_DIR>。
        root = list_folder_page(client, "", None)
        emit_log("INFO", "list.page", EXIT_OK, f"app_folder root entries={len(root['entries'])}")
        entries, fresh_cursor = full_scan_inbox(client, cfg)
        return entries, fresh_cursor
    try:
        page = list_folder_page(client, cfg.inbox_dir, cursor)
        entries, new_cursor = list(page["entries"]), page["cursor"]
        # 增量路径也可能一页不足，继续翻到 has_more=false 后保存末页 cursor。
        while page["has_more"]:
            page = list_folder_page(client, cfg.inbox_dir, page["cursor"])
            entries.extend(page["entries"])
            new_cursor = page["cursor"]
        return entries, new_cursor
    except ApiError as exc:
        if "invalid_cursor" not in exc.error_summary:
            raise
        emit_log("WARN", "cursor.invalid", EXIT_VERIFY,
                 "cursor expired or reset; rebuild from full list",
                 err="E_VERIFY: " + exc.error_summary)
        entries, new_cursor = full_scan_inbox(client, cfg)
        state["cursor"] = new_cursor  # 重建成功后由调用方在新条目处理完成后持久化。
        emit_log("INFO", "cursor.rebuilt", EXIT_OK,
                 f"full rescan entries={len(entries)} cursor_len={len(new_cursor)}")
        return entries, new_cursor
```
条件：见卡头前提；本段另需 `<CURSOR_STATE>` 所在目录可读写；`list_folder` 与 `continue` 需要 `files.metadata.read` scope。
检测/噪声：Dropbox 审计日志出现 `list_folder` 与 `list_folder/continue`；`invalid_cursor` 会紧接一次 `path=<INBOX_DIR>` 的全量列举；本地状态文件写入对应 Sysmon 11 / auditd `rename`。

### 6. 任务下载与 `content_hash` 校验

本段定义 `sha256_hex`、`verify_content_hash`、`parse_api_result_header` 与 `download_file`。下载走 `<DROPBOX_CONTENT_BASE>/2/files/download`，路径放 `Dropbox-API-Arg` 头；元数据在 `Dropbox-API-Result` 头；`path/not_found` 返回 `None` 让调用方跳过告警，摘要不符抛 `E_VERIFY` 且不执行。

以下为 `dropbox_poll.py` 第 6/13 段，内容到 `download_file` 结束。

```python
def sha256_hex(data: bytes) -> str:
    """计算字节串的 SHA-256 十六进制串；输入任意 bytes，返回 64 位小写十六进制字符串。"""
    return hashlib.sha256(data).hexdigest()


def verify_content_hash(data: bytes, expected: str) -> str:
    """比对下载内容与 Dropbox content_hash；输入字节串与期望摘要，返回实际摘要；不符抛 E_VERIFY。"""
    actual = hashlib.sha256(data).hexdigest()
    if not isinstance(expected, str) or not hmac.compare_digest(actual, expected.lower()):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "content_hash mismatch")
    return actual


def parse_api_result_header(resp: Any) -> dict[str, Any]:
    """解析 Dropbox-API-Result 响应头中的 JSON 元数据；缺失或非法返回空字典，不中断流程。"""
    raw = resp.headers.get("Dropbox-API-Result")
    if not raw:
        return {}
    try:
        doc = json.loads(raw)
        return doc if isinstance(doc, dict) else {}
    except ValueError:
        return {}


def download_file(client: RequestsTransport, path: str,
                  expected_hash: str | None = None) -> bytes | None:
    """下载单个任务文件并校验 SHA-256；path/not_found 返回 None（跳过并告警），摘要不符抛 E_VERIFY。"""
    started = time.monotonic()
    # ensure_ascii=True 让头值为 ASCII JSON，避免非 ASCII 路径触发 HTTP 头编码错误。
    arg = json.dumps({"path": path}, ensure_ascii=True, separators=(",", ":"))
    try:
        resp = client.call(client.cfg.dropbox_content_base, "/2/files/download",
                           headers={"Dropbox-API-Arg": arg})
    except ApiError as exc:
        if "path/not_found" in exc.error_summary:
            # 任务已被测试方移走：跳过并告警，不终止本轮其他任务。
            emit_log("WARN", "task.missing", EXIT_ARG,
                     f"download skipped: path/not_found {path}",
                     err="E_NOT_FOUND: path/not_found")
            return None
        raise
    data = resp.content
    meta = parse_api_result_header(resp)
    # 优先核对响应头元数据中的 content_hash，其次核对列表条目给出的 content_hash。
    expected = meta.get("content_hash") or expected_hash
    if expected:
        digest = verify_content_hash(data, str(expected))
    else:
        digest = hashlib.sha256(data).hexdigest()
    emit_log("INFO", "download.ok", EXIT_OK,
             f"download ok path={path} hash={digest[:8]}",
             bytes_=len(data), duration_ms=int((time.monotonic() - started) * 1000))
    emit_log("DEBUG", "hash.verified", EXIT_OK, f"content_hash verified path={path}")
    return data
```
条件：见卡头前提；本段需要 `files.content.read` scope；`path` 已由调用方经 `safe_app_folder_path` 校验在 `<INBOX_DIR>` 内。
检测/噪声：Dropbox 审计日志出现 `download` 事件与下载字节量；`path/not_found` 在代理侧表现为 409/404 类响应并伴随后续无上传，本卡记 `task.missing`（`E_NOT_FOUND`）。

### 7. 任务解析与安全执行

本段定义 `parse_task`、`task_summary` 与 `execute_task`：任务文件为严格 JSON 对象，只接受 `ping`/`echo` 两个教学命令，`task_id` 缺失时由路径摘要派生；执行阶段不调用 `subprocess`/`eval`，只生成确定性的 JSON 回执字节并限制大小。`task_summary` 供日志只记命令名与文本长度，不写正文。

以下为 `dropbox_poll.py` 第 7/13 段，内容到 `execute_task` 结束。

```python
def parse_task(data: bytes, entry_path: str) -> dict[str, Any]:
    """解析任务文件：严格 JSON、16 位十六进制 task_id、command 仅 ping/echo；非法抛 E_VERIFY。"""
    if len(data) > MAX_TASK_BYTES:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "task file too large")
    doc = read_strict_json(data, "task")
    tid = doc.get("task_id") or hashlib.sha256(entry_path.encode("utf-8")).hexdigest()[:16]
    if not isinstance(tid, str) or not TASK_ID_RE.fullmatch(tid):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "task_id must be 16 lowercase hex chars")
    cmd = doc.get("command")
    if cmd not in ("ping", "echo"):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "unsupported command")
    text = doc.get("text", "")
    if not isinstance(text, str) or len(text) > 12000:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "echo text invalid or over 12000 chars")
    return {"task_id": tid, "command": cmd, "text": text}


def task_summary(task: dict[str, Any]) -> str:
    """构造脱敏任务摘要：只含命令名与文本长度；输入已解析任务字典，返回单行字符串。"""
    # 不把 echo 文本或任何任务正文写进日志，避免回显内容进入自产记录。
    cmd, text = task["command"], task["text"]
    return f"command={cmd} chars={len(text)}"


def execute_task(task: dict[str, Any]) -> bytes:
    """安全执行教学任务：ping 返回 pong，echo 回显文本；不执行任何系统命令，返回 UTF-8 JSON 字节。"""
    if task["command"] == "ping":
        output: dict[str, Any] = {"pong": True}
    else:
        # echo 只回显受限文本，供靶场构造不同大小的结果以验证小上传与分片上传两条路径。
        output = {"echo": task["text"]}
    result = {"task_id": task["task_id"], "status": "ok", "output": output}
    raw = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_RESULT_BYTES:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "result exceeds lab size cap")
    return raw
```
条件：见卡头前提；任务文件由测试方放入 `<INBOX_DIR>`，本段不解析或执行任何 shell 语法，不导入 `subprocess`。
检测/噪声：解析与执行均发生在本机进程内，无独立网络行为；`task.recv` 仅记录 `task_id` 与命令名，不写 `echo` 文本，避免结果正文进入自产日志。

### 8. 小文件上传与 `upload_session` 三段式

本段定义 `upload_small`、`upload_session_start`、`upload_session_append`、`upload_session_finish` 与 `upload_result`。按 `--upload-threshold` 选择单请求 `/2/files/upload` 或 `upload_session` 三段式；两条路径都校验服务端返回的 `content_hash` 与本地全量 SHA-256 一致。

以下为 `dropbox_poll.py` 第 8/13 段，内容到 `upload_result` 结束。

```python
def upload_small(client: RequestsTransport, path: str, data: bytes) -> str:
    """单请求上传：POST /2/files/upload；输入路径与字节，返回服务端 content_hash。"""
    arg = {"path": path, "mode": "overwrite", "autorename": False, "mute": True}
    resp = client.call(client.cfg.dropbox_content_base, "/2/files/upload",
                       data=data, headers={
                           "Content-Type": "application/octet-stream",
                           "Dropbox-API-Arg": json.dumps(arg, ensure_ascii=True, separators=(",", ":"))})
    meta = parse_api_result_header(resp)
    return str(meta.get("content_hash", ""))


def upload_session_start(client: RequestsTransport, first_chunk: bytes) -> str:
    """启动上传会话：POST /2/files/upload_session/start（close=false）；返回 session_id。"""
    arg = {"close": False}
    resp = client.call(client.cfg.dropbox_content_base, "/2/files/upload_session/start",
                       data=first_chunk, headers={
                           "Content-Type": "application/octet-stream",
                           "Dropbox-API-Arg": json.dumps(arg, separators=(",", ":"))})
    try:
        return str(resp.json()["session_id"])
    except (ValueError, KeyError) as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "upload_session/start response invalid") from exc


def upload_session_append(client: RequestsTransport, session_id: str,
                          offset: int, chunk: bytes) -> None:
    """追加中间分片：POST /2/files/upload_session/append_v2；offset 为已发送总字节数。"""
    arg = {"cursor": {"session_id": session_id, "offset": offset}, "close": False}
    client.call(client.cfg.dropbox_content_base, "/2/files/upload_session/append_v2",
                data=chunk, headers={
                    "Content-Type": "application/octet-stream",
                    "Dropbox-API-Arg": json.dumps(arg, separators=(",", ":"))})


def upload_session_finish(client: RequestsTransport, session_id: str,
                          offset: int, last_chunk: bytes, path: str) -> str:
    """结束上传会话：POST /2/files/upload_session/finish，提交 commit 并返回 content_hash。"""
    arg = {"cursor": {"session_id": session_id, "offset": offset},
           "commit": {"path": path, "mode": "overwrite", "autorename": False, "mute": True}}
    resp = client.call(client.cfg.dropbox_content_base, "/2/files/upload_session/finish",
                       data=last_chunk, headers={
                           "Content-Type": "application/octet-stream",
                           "Dropbox-API-Arg": json.dumps(arg, ensure_ascii=True, separators=(",", ":"))})
    meta = parse_api_result_header(resp)
    if not meta:
        # 部分代理或服务端把元数据放在响应体 JSON 中，兼容读取但不改变服务端语义。
        try:
            meta = resp.json() if isinstance(resp.json(), dict) else {}
        except ValueError:
            meta = {}
    return str(meta.get("content_hash", ""))


def upload_result(client: RequestsTransport, path: str, data: bytes) -> str:
    """按阈值选择单请求或会话上传，并核对服务端 content_hash 与本地 SHA-256；返回摘要。"""
    local_hash = hashlib.sha256(data).hexdigest()
    if len(data) <= client.cfg.upload_threshold:
        remote_hash = upload_small(client, path, data)
        event = "upload.ok"
    else:
        # 会话模式：首块 start，中间块 append_v2，末块 finish；每步 offset 精确累加。
        chunks = [data[i:i + UPLOAD_CHUNK] for i in range(0, len(data), UPLOAD_CHUNK)]
        if len(chunks) < 2:
            # 阈值小于片大小时仍须至少切两块，确保 append_v2 与 finish 路径都被覆盖。
            half = max(len(data) // 2, 1)
            chunks = [data[:half], data[half:]]
        sid = upload_session_start(client, chunks[0])
        offset = len(chunks[0])
        for chunk in chunks[1:-1]:
            upload_session_append(client, sid, offset, chunk)
            offset += len(chunk)
        remote_hash = upload_session_finish(client, sid, offset, chunks[-1], path)
        event = "upload.session.ok"
    if remote_hash and not hmac.compare_digest(local_hash, remote_hash.lower()):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "uploaded content_hash mismatch")
    emit_log("INFO", event, EXIT_OK, f"upload ok path={path} hash={local_hash[:8]}",
             bytes_=len(data))
    return local_hash
```
条件：见卡头前提；本段需要 `files.content.write` scope，`path` 须经调用方校验在 `<OUTBOX_DIR>` 内；靶场可用 `--upload-threshold` 调低分界以触达会话路径。
检测/噪声：Dropbox 审计日志出现 `upload` 或 `upload_session/start`、`append_v2`、`finish` 事件及上传字节量；代理侧可见 `Content-Type: application/octet-stream` 与 `Dropbox-API-Arg` 头（TLS 内）。

### 9. `move_v2`、游标持久化与轮询编排

本段定义 `move_result`、`poll_once` 与 `run_poll`：对每条未处理任务执行「下载校验 → 解析执行 → 上传 `<OUTBOX_DIR>` → `move_v2` 到 `<DONE_DIR>` → 持久化 cursor 与 seen」；网络与限流按指数退避处理，任务格式错误记 `task.rejected` 并越过，避免毒丸阻塞队列。

以下为 `dropbox_poll.py` 第 9/13 段，内容到 `run_poll` 结束。

```python
def move_result(client: RequestsTransport, from_path: str, to_path: str) -> dict[str, Any]:
    """POST /2/files/move_v2 把结果从 <OUTBOX_DIR> 归档到 <DONE_DIR>；返回响应元数据。"""
    body = {"from_path": from_path, "to_path": to_path,
            "autorename": False, "allow_shared_folder": False}
    resp = client.call(client.cfg.dropbox_api_base, "/2/files/move_v2", json_body=body)
    try:
        doc = resp.json()
        meta = doc.get("metadata", doc)
    except ValueError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "move_v2 response invalid") from exc
    return meta if isinstance(meta, dict) else {}


def process_entry(client: RequestsTransport, cfg: Config,
                  state: dict[str, Any], entry: dict[str, Any], cursor: str) -> bool:
    """处理单个目录条目；返回 True 表示已处理或可安全跳过，抛 CardError 表示需要中止本轮。"""
    if entry.get(".tag") != "file":
        return False  # 目录条目只作结构线索，不作为任务。
    raw_path = entry.get("path_lower") or entry.get("path_display") or ""
    allowed = (cfg.inbox_dir,)
    try:
        path = safe_app_folder_path(raw_path, allowed_dirs=allowed)
    except CardError:
        # App Folder 外的访问尝试或异常路径：告警并跳过，不执行也不移动。
        emit_log("WARN", "path.rejected", EXIT_VERIFY,
                 f"entry outside allowed dirs skipped: path={json_text(raw_path, 120)}",
                 err="E_VERIFY: path outside configured directories")
        return True
    digest = sha256_hex(path.encode("utf-8"))
    if digest in state["seen"]:
        # cursor 重建或 at-least-once 重取时命中 seen，直接跳过旧任务。
        return True
    data = download_file(client, path, entry.get("content_hash"))
    if data is None:
        return True  # path/not_found 已告警，继续后续条目。
    try:
        task = parse_task(data, path)
    except CardError as exc:
        # 毒丸任务记 WARN 并加入 seen，保证游标可以越过它。
        emit_log("WARN", "task.rejected", EXIT_ARG,
                 f"task rejected path={path}", err=f"{exc.short}: {exc.detail}")
        state["seen"].append(digest)
        state["seen"] = state["seen"][-MAX_SEEN:]
        save_state(cfg, state)
        return True
    tid = task["task_id"]
    emit_log("INFO", "task.recv", EXIT_OK, "task accepted " + task_summary(task), task_id=tid)
    result_bytes = execute_task(task)
    out_path = safe_app_folder_path(f"{cfg.outbox_dir}/{tid}.json",
                                    allowed_dirs=(cfg.outbox_dir,))
    done_path = safe_app_folder_path(f"{cfg.done_dir}/{tid}.json",
                                     allowed_dirs=(cfg.done_dir,))
    upload_result(client, out_path, result_bytes)
    move_result(client, out_path, done_path)
    emit_log("INFO", "move.done", EXIT_OK, f"move_v2 ok {out_path} -> {done_path}", task_id=tid)
    # 上传与归档都成功后才推进本地游标与 seen，保证至少一次语义。
    state["seen"].append(digest)
    state["seen"] = state["seen"][-MAX_SEEN:]
    state["last_task_id"] = tid
    state["cursor"] = cursor
    save_state(cfg, state)
    return True


def poll_once(client: RequestsTransport, cfg: Config, state: dict[str, Any],
              net_streak: int, streak_429: int) -> tuple[int, int, int]:
    """执行一次「列举 + 逐条处理」；返回 (net_streak, streak_429, 本轮处理条目数)。"""
    entries, cursor = collect_inbox_entries(client, cfg, state)
    processed = 0
    for entry in entries:
        try:
            if process_entry(client, cfg, state, entry, cursor):
                processed += 1
            streak_429 = 0
        except ApiError as exc:
            if exc.status == 429:
                # 429 按 Retry-After 分片退避，连续超限则退出 2。
                sleep_backoff(exc.retry_after)
                streak_429 += 1
                if streak_429 >= MAX_429_STREAK:
                    raise CardError(EXIT_NET, "E_RATE_LIMIT", "429 retry limit reached") from exc
                continue
            raise CardError(exc.code, exc.short, exc.error_summary) from exc
        except CardError:
            raise
    # 本轮没有任务时也需要把最新 cursor 落盘，避免下轮重复列举同一页。
    if state.get("cursor") != cursor:
        state["cursor"] = cursor
        save_state(cfg, state)
    return net_streak, streak_429, processed


def sleep_backoff(seconds: float) -> None:
    """按 ≤2 秒切片休眠以便 Ctrl+C 及时中断；输入秒数，无返回值。"""
    remaining = min(max(seconds, 0.0), MAX_BACKOFF_SEC)
    while remaining > 0:
        step = min(remaining, 2.0)
        time.sleep(step)
        remaining -= step


def run_poll(client: RequestsTransport, cfg: Config) -> None:
    """主轮询循环：加载状态、处理任务、空轮休眠与网络指数退避；Ctrl+C 正常退出 0。"""
    state = load_state(cfg)
    net_streak, streak_429 = 0, 0
    rounds = 0
    try:
        while cfg.max_polls == 0 or rounds < cfg.max_polls:
            started = time.monotonic()
            try:
                net_streak, streak_429, processed = poll_once(client, cfg, state, net_streak, streak_429)
                net_streak = 0
            except ApiError as exc:
                if exc.status != 429:
                    raise
                sleep_backoff(exc.retry_after)
                streak_429 += 1
                if streak_429 >= MAX_429_STREAK:
                    raise CardError(EXIT_NET, "E_RATE_LIMIT", "429 retry limit reached") from exc
            except CardError as exc:
                if exc.short in ("E_NET", "E_TIMEOUT", "E_INTERNAL"):
                    # 网络与 5xx 按 2/4/8/16/30... 秒退避，避免密集重试风暴。
                    net_streak += 1
                    if net_streak > MAX_NET_STREAK:
                        raise
                    sleep_backoff(min(2 ** net_streak, 30))
                    continue
                raise
            rounds += 1
            elapsed = time.monotonic() - started
            # 空轮按 poll_interval 休眠；有任务时已进入多请求往返，无需再额外等待。
            if processed == 0 and elapsed < cfg.poll_interval:
                time.sleep(cfg.poll_interval - elapsed)
    except KeyboardInterrupt:
        emit_log("INFO", "poll.stop", EXIT_OK, "interrupted; cursor state preserved",
                 secrets_list=client.secrets)
```
条件：见卡头前提；`run_poll` 需要 `<CURSOR_STATE>` 可读写与三项最小 scopes；`--run` 下仅处理授权测试数据。
检测/噪声：一次完整任务产生 `download`、`upload` 或 `upload_session/*`、`move_v2`、`list_folder/continue` 的连续审计事件；429/401 对应 `api.rate_limited`/`api.auth_retry`；`path.rejected` 与 `path/not_found` 分别记录越界与跳过。

### 10. 纯标准库离线自检单元

本段提供 `run_selftest`：只用标准库在内存中断言路径边界、`content_hash` 校验、严格 JSON 解析、任务解析与执行、错误码映射、`Retry-After` 解析与凭据脱敏，全部通过后向 `stdout` 输出 `self-check ok`。不导入 `requests`、不打开套接字、不读写磁盘文件。

以下为 `dropbox_poll.py` 第 10/13 段，内容到 `run_selftest` 结束。

```python
def run_selftest(cfg: Config) -> None:
    """纯内存断言核心不变量；输入已合并配置，失败抛 E_VERIFY，成功打印 self-check ok。"""
    # 1) 默认配置与非回环 http 拒绝：确保离线默认形态与 TLS 约束成立。
    assert validate_config(Config(mode="selftest")).mode == "selftest"
    bad_url = Config(dropbox_api_base="https://example.invalid", mode="selftest")
    try:
        validate_config(bad_url)
        raise AssertionError("non-loopback URL must be validated")
    except CardError as exc:
        assert exc.short == "E_ARG"

    # 2) App Folder 路径边界：允许目录内文件与根空串，拒绝 .. 与越界目录。
    inbox = "/cskf-lab/inbox"
    assert safe_app_folder_path(inbox + "/task.json", allowed_dirs=(inbox,)) == inbox + "/task.json"
    assert safe_app_folder_path("", allow_empty=True) == ""
    for bad in (inbox + "/../outbox/x.json", "/outside/x.json", inbox + "//x", inbox + "/\x00x"):
        try:
            safe_app_folder_path(bad, allowed_dirs=(inbox,))
            raise AssertionError("unsafe path accepted: " + bad)
        except CardError as exc:
            assert exc.short == "E_VERIFY"

    # 3) 禁用 scope 在启动前被拒绝（最小权限核对）。
    try:
        validate_config(Config(mode="selftest", app_scopes=["files.content.read", "sharing.read"]))
        raise AssertionError("forbidden scope accepted")
    except CardError as exc:
        assert exc.short == "E_ARG"

    # 4) content_hash 校验：正确摘要通过，篡改内容抛 E_VERIFY。
    payload = b'{"task_id":"0f1e2d3c4b5a6978","command":"ping"}'
    digest = sha256_hex(payload)
    assert verify_content_hash(payload, digest) == digest
    try:
        verify_content_hash(payload + b" ", digest)
        raise AssertionError("hash mismatch not detected")
    except CardError as exc:
        assert exc.short == "E_VERIFY"

    # 5) 严格 JSON 与任务解析：拒绝重复键、NaN、未知命令。
    try:
        read_strict_json(b'{"a":1,"a":2}', "selftest")
        raise AssertionError("duplicate key accepted")
    except CardError as exc:
        assert exc.short == "E_JSON"
    try:
        read_strict_json(b'{"x":NaN}', "selftest")
        raise AssertionError("NaN accepted")
    except CardError as exc:
        assert exc.short == "E_JSON"
    task = parse_task(payload, inbox + "/task-01.json")
    assert task["task_id"] == "0f1e2d3c4b5a6978" and task["command"] == "ping"
    result = json.loads(execute_task(task).decode("utf-8"))
    assert result["status"] == "ok" and result["output"]["pong"] is True
    try:
        parse_task(b'{"command":"shell"}', inbox + "/task-02.json")
        raise AssertionError("unsupported command accepted")
    except CardError as exc:
        assert exc.short == "E_VERIFY"

    # 6) 错误码映射与 Retry-After 解析：覆盖 401/429/invalid_cursor/path/not_found。
    assert code_from_status(401) == EXIT_PERM and status_short_code(401, "") == "E_AUTH"
    assert status_short_code(429, "") == "E_RATE_LIMIT"
    assert status_short_code(400, "invalid_cursor/expired") == "E_VERIFY"
    assert status_short_code(404, "path/not_found") == "E_NOT_FOUND"
    assert parse_retry_after("1") == 1.0 and parse_retry_after(None) == 5.0
    assert parse_retry_after("bad") == 5.0 and parse_retry_after("99999") == MAX_BACKOFF_SEC

    # 7) 脱敏与分片切分：已知机密与 sl.* 形态 token 均被替换，结果可触发会话上传。
    assert "***" in mask_secrets("token=sl.abcdefgh1234 refresh=FAKE_REFRESH", ["FAKE_REFRESH"])
    assert "sl.abcdefgh" not in mask_secrets("token=sl.abcdefgh1234", [])
    big = b"x" * (UPLOAD_CHUNK * 2 + 17)
    assert len([big[i:i + UPLOAD_CHUNK] for i in range(0, len(big), UPLOAD_CHUNK)]) == 3
    emit_log("INFO", "selftest.ok", EXIT_OK, "self-check ok", secrets_list=[])
    sys.stdout.write("self-check ok\n")
```
条件：见卡头前提；`--selftest` 只读 argv 与环境变量，不导入 `requests`、不开套接字、不写任何文件。
检测/噪声：仅向 `stdout` 输出 `self-check ok` 与 `stderr` 上一条 `selftest.ok`，无网络或文件系统事件。

### 11. 回环 mock 服务：状态、OAuth2 与列目录

本段定义 `MockState`（内存文件表、游标表、access token 集合与场景计数器）以及 `mock_oauth2_token`、`mock_list_folder`、`mock_list_folder_continue` 三个处理函数，用受控的 401、429 与 `invalid_cursor` 触发客户端对应分支。

以下为 `dropbox_poll.py` 第 11/13 段，内容到 `mock_list_folder_continue` 结束。

```python
class MockState:
    """回环 mock 的内存状态；仅服务 127.0.0.1，不写磁盘，不保存真实凭据。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.folders = {"", "/cskf-lab", "/cskf-lab/inbox", "/cskf-lab/outbox", "/cskf-lab/done"}
        self.files: dict[str, bytes] = {}
        self.cursors: dict[str, tuple[str, int]] = {}
        self.access_tokens: set[str] = set()
        self.sessions: dict[str, bytearray] = {}
        self.cursor_seq = 0
        self.continue_calls = 0
        self.list_calls = 0
        self.fail_401_once = True       # 第一次 list_folder 返回 401，触发刷新一次。
        self.fail_429_once = True       # 第一次 continue 返回 429 + Retry-After: 1。
        self.fail_invalid_cursor = True # 第二次 continue 返回 invalid_cursor，触发全量重建。
        self.vanish_paths: set[str] = set()  # 下载时返回 path/not_found 的路径。
        self.events: dict[str, int] = {}

    def record(self, name: str) -> None:
        """累加场景事件计数，供 run_mock 结束前核对所有分支均已触达。"""
        self.events[name] = self.events.get(name, 0) + 1

    def make_cursor(self, path: str, offset: int) -> str:
        """分配单调游标并登记 (目录, 偏移)；输入路径与条目偏移，返回不透明游标串。"""
        self.cursor_seq += 1
        token = f"mock-cur-{self.cursor_seq}"
        self.cursors[token] = (path, offset)
        return token

    def entries_of(self, path: str) -> list[dict[str, Any]]:
        """构造目录条目列表：根目录返回子目录，任务目录返回该目录下文件及 content_hash。"""
        out: list[dict[str, Any]] = []
        prefix = path.rstrip("/") + "/"
        for folder in sorted(self.folders):
            if folder and not folder.startswith("/"):
                continue
            if path == "" and folder.startswith("/cskf-lab/") and "/" not in folder[len("/cskf-lab/"):]:
                out.append({".tag": "folder", "name": folder.rsplit("/", 1)[-1], "path_lower": folder})
            elif folder.startswith(prefix) and "/" not in folder[len(prefix):]:
                out.append({".tag": "folder", "name": folder.rsplit("/", 1)[-1], "path_lower": folder})
        for name, data in sorted(self.files.items()):
            if name.startswith(prefix) and "/" not in name[len(prefix):]:
                out.append({".tag": "file", "name": name.rsplit("/", 1)[-1], "path_lower": name,
                            "size": len(data), "content_hash": hashlib.sha256(data).hexdigest()})
        return out


def mock_authorized(handler: BaseHTTPRequestHandler, state: MockState) -> bool:
    """校验 Bearer access token 是否在 mock 的有效集合内；失败回 401 并记 http401。"""
    auth = handler.headers.get("Authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else ""
    if token in state.access_tokens:
        return True
    state.record("http401")
    handler._send_json(401, {"error_summary": "invalid_access_token/..."},
                       {"WWW-Authenticate": 'Bearer error="invalid_token"'})
    return False


def mock_oauth2_token(handler: BaseHTTPRequestHandler, state: MockState, body: bytes) -> None:
    """模拟 /oauth2/token：校验四个表单字段，签发短期假 access token；不记录机密值。"""
    form = urllib.parse.parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
    required = ("grant_type", "client_id", "client_secret", "refresh_token")
    if form.get("grant_type") != ["refresh_token"] or not all(form.get(k) for k in required):
        state.record("bad_oauth")
        handler._send_json(400, {"error": "invalid_grant", "error_description": "invalid refresh form"})
        return
    token = "sl." + secrets.token_urlsafe(24)
    with state.lock:
        state.access_tokens.add(token)
    state.record("oauth2_token")
    handler._send_json(200, {"access_token": token, "token_type": "bearer", "expires_in": 14400})


def mock_list_folder(handler: BaseHTTPRequestHandler, state: MockState, body: bytes) -> None:
    """模拟 /2/files/list_folder；收件目录首页只给 2 条并保持 has_more=true 以触发 continue。"""
    if not mock_authorized(handler, state):
        return
    try:
        req = json.loads(body.decode("utf-8"))
        path = req.get("path", "")
    except (ValueError, AttributeError):
        handler._send_json(400, {"error_summary": "invalid_request/..."})
        return
    state.list_calls += 1
    if state.fail_401_once and state.list_calls == 1:
        # 首次列目录返回 401，验证客户端只刷新一次并重试同一请求。
        state.fail_401_once = False
        state.record("http401")
        handler._send_json(401, {"error_summary": "invalid_access_token/..."},
                           {"WWW-Authenticate": 'Bearer error="invalid_token"'})
        return
    with state.lock:
        entries = state.entries_of(path)
        state.record("list_folder")
        # 收件目录且条目多于 2 时先返回前 2 条，强制走 /2/files/list_folder/continue。
        if path == "/cskf-lab/inbox" and len(entries) > 2:
            cursor = state.make_cursor(path, 2)
            handler._send_json(200, {"entries": entries[:2], "cursor": cursor, "has_more": True})
        else:
            cursor = state.make_cursor(path, len(entries))
            handler._send_json(200, {"entries": entries, "cursor": cursor, "has_more": False})


def mock_list_folder_continue(handler: BaseHTTPRequestHandler, state: MockState, body: bytes) -> None:
    """模拟 /2/files/list_folder/continue；按调用序注入 429 与 invalid_cursor。"""
    if not mock_authorized(handler, state):
        return
    try:
        cursor = json.loads(body.decode("utf-8")).get("cursor", "")
    except ValueError:
        handler._send_json(400, {"error_summary": "invalid_cursor/malformed"})
        return
    with state.lock:
        state.continue_calls += 1
        state.record("list_folder/continue")
        if state.fail_429_once and state.continue_calls == 1:
            state.fail_429_once = False
            state.record("http429")
            handler._send_json(429, {"error_summary": "too_many_requests/..."}, {"Retry-After": "1"})
            return
        if state.fail_invalid_cursor and state.continue_calls == 2:
            state.fail_invalid_cursor = False
            state.record("invalid_cursor")
            handler._send_json(400, {"error_summary": "invalid_cursor/expired",
                                     "error": {".tag": "invalid_cursor",
                                               "invalid_cursor": {".tag": "expired"}}})
            return
        path, offset = state.cursors.get(cursor, ("", 0))
        entries = state.entries_of(path)[offset:]
        new_cursor = state.make_cursor(path, offset + len(entries))
        handler._send_json(200, {"entries": entries, "cursor": new_cursor, "has_more": False})
```
条件：见卡头前提；mock 仅在 `127.0.0.1:<LOCAL_PORT>` 监听，凭据全部为内存随机假值，不写磁盘。
检测/噪声：mock 通过 `stderr` 上 `component="mockdbx"` 的 JSONL 记录每次 API 动作与注入的 401/429/`invalid_cursor`/`path/not_found`；不记录表单凭据原文。

### 12. 回环 mock 服务：下载、上传与上传会话

本段实现 `mock_download`、`mock_upload`、`mock_upload_session_start`、`mock_upload_session_append_v2` 与 `mock_upload_session_finish`，以内存字典模拟 Dropbox 内容域的 `Dropbox-API-Arg`/`Dropbox-API-Result` 头协议与 `content_hash` 计算；`vanish_paths` 触发 `path/not_found` 分支。

以下为 `dropbox_poll.py` 第 12/13 段，内容到 `mock_upload_session_finish` 结束。

```python
def mock_dropbox_arg(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    """解析 Dropbox-API-Arg 请求头中的 JSON；缺失或非法时抛 ValueError。"""
    raw = handler.headers.get("Dropbox-API-Arg", "")
    doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise ValueError("Dropbox-API-Arg must be object")
    return doc


def mock_download(handler: BaseHTTPRequestHandler, state: MockState, body: bytes) -> None:
    """模拟 /2/files/download：返回原始字节并以 Dropbox-API-Result 头给出 content_hash。"""
    if not mock_authorized(handler, state):
        return
    try:
        path = mock_dropbox_arg(handler)["path"]
    except (ValueError, KeyError):
        handler._send_json(400, {"error_summary": "invalid_arg/..."})
        return
    with state.lock:
        state.record("/2/files/download")
        if path in state.vanish_paths or path not in state.files:
            state.record("path_not_found")
            # 下载端点的路径不存在常用 409 + error_summary 表示；客户端按摘要文本识别。
            handler._send_json(409, {"error_summary": "path/not_found/...",
                                     "error": {".tag": "path", "path": {".tag": "not_found"}}})
            return
        data = state.files[path]
        meta = {"name": path.rsplit("/", 1)[-1], "path_lower": path,
                "size": len(data), "content_hash": hashlib.sha256(data).hexdigest()}
        handler._send_bytes(200, data, {"Dropbox-API-Result": json.dumps(meta, separators=(",", ":"))})


def mock_upload(handler: BaseHTTPRequestHandler, state: MockState, body: bytes) -> None:
    """模拟 /2/files/upload：按 Dropbox-API-Arg.path 写入内存文件，回传 content_hash。"""
    if not mock_authorized(handler, state):
        return
    try:
        path = mock_dropbox_arg(handler)["path"]
    except (ValueError, KeyError):
        handler._send_json(400, {"error_summary": "invalid_arg/..."})
        return
    with state.lock:
        state.files[path] = body
        state.record("/2/files/upload")
        meta = {"path_lower": path, "size": len(body),
                "content_hash": hashlib.sha256(body).hexdigest()}
        handler._send_bytes(200, json.dumps(meta, separators=(",", ":")).encode("utf-8"),
                            {"Content-Type": "application/json",
                             "Dropbox-API-Result": json.dumps(meta, separators=(",", ":"))})


def mock_upload_session_start(handler: BaseHTTPRequestHandler, state: MockState, body: bytes) -> None:
    """模拟 upload_session/start：创建会话并保存首块，返回 session_id。"""
    if not mock_authorized(handler, state):
        return
    sid = "mock-sess-" + secrets.token_hex(8)
    with state.lock:
        state.sessions[sid] = bytearray(body)
        state.record("upload_session/start")
    handler._send_json(200, {"session_id": sid})


def mock_upload_session_append_v2(handler: BaseHTTPRequestHandler, state: MockState, body: bytes) -> None:
    """模拟 upload_session/append_v2：核对 cursor.offset 与已收字节一致后追加中间块。"""
    if not mock_authorized(handler, state):
        return
    try:
        arg = mock_dropbox_arg(handler)
        sid, offset = arg["cursor"]["session_id"], int(arg["cursor"]["offset"])
    except (ValueError, KeyError, TypeError):
        handler._send_json(400, {"error_summary": "invalid_cursor/..."})
        return
    with state.lock:
        buf = state.sessions.get(sid)
        state.record("upload_session/append_v2")
        if buf is None or len(buf) != offset:
            handler._send_json(400, {"error_summary": "offset_mismatch/..."})
            return
        buf.extend(body)
    handler._send_json(200, {"session_id": sid, "offset": offset + len(body)})


def mock_upload_session_finish(handler: BaseHTTPRequestHandler, state: MockState, body: bytes) -> None:
    """模拟 upload_session/finish：追加末块，提交到 commit.path 并回传全量 content_hash。"""
    if not mock_authorized(handler, state):
        return
    try:
        arg = mock_dropbox_arg(handler)
        sid, offset = arg["cursor"]["session_id"], int(arg["cursor"]["offset"])
        path = arg["commit"]["path"]
    except (ValueError, KeyError, TypeError):
        handler._send_json(400, {"error_summary": "invalid_arg/..."})
        return
    with state.lock:
        buf = state.sessions.pop(sid, None)
        state.record("upload_session/finish")
        if buf is None or len(buf) != offset:
            handler._send_json(400, {"error_summary": "offset_mismatch/..."})
            return
        buf.extend(body)
        data = bytes(buf)
        state.files[path] = data
        meta = {"path_lower": path, "size": len(data),
                "content_hash": hashlib.sha256(data).hexdigest()}
    handler._send_bytes(200, json.dumps(meta, separators=(",", ":")).encode("utf-8"),
                        {"Content-Type": "application/json",
                         "Dropbox-API-Result": json.dumps(meta, separators=(",", ":"))})
```
条件：见卡头前提；mock 的 `Dropbox-API-Arg` 与 `Dropbox-API-Result` 头只用于本地回环协议对照，不触达任何外部内容域。
检测/噪声：回环 HTTP 请求在受控代理侧可见 `Dropbox-API-Arg` JSON 路径前缀与 `application/octet-stream` 体长；mock 的 `component="mockdbx"` 日志逐个记录下载、上传与上传会话事件。

### 13. `move_v2`、mock 调度、场景装配与程序入口

本段定义 `mock_move_v2`、薄 HTTP 处理器 `MockHandler`、`start_mock`、`run_mock` 与 `main`。`start_mock` 在内存中种入三个任务（小结果、需分片的大结果、预置消失条目），`run_mock` 核对全部 API 与异常分支均被触达，`main` 汇总分层异常并按 D02 返回退出码 0–4。

以下为 `dropbox_poll.py` 第 13/13 段，内容到 `main` 结束。

```python
def mock_move_v2(handler: BaseHTTPRequestHandler, state: MockState, body: bytes) -> None:
    """模拟 /2/files/move_v2：校验 from_path 存在后移动到 to_path 并返回元数据。"""
    if not mock_authorized(handler, state):
        return
    try:
        req = json.loads(body.decode("utf-8"))
        src, dst = req["from_path"], req["to_path"]
    except (ValueError, KeyError):
        handler._send_json(400, {"error_summary": "invalid_arg/..."})
        return
    with state.lock:
        state.record("/2/files/move_v2")
        if src not in state.files:
            handler._send_json(409, {"error_summary": "path/not_found/from_lookup"})
            return
        data = state.files.pop(src)
        state.files[dst] = data
        meta = {".tag": "file", "path_lower": dst, "size": len(data),
                "content_hash": hashlib.sha256(data).hexdigest()}
    handler._send_json(200, {"metadata": meta})


class MockHandler(BaseHTTPRequestHandler):
    """仅绑定 127.0.0.1 的回环处理器；覆写 log_message 防止默认请求行泄漏头信息。"""

    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        # BaseHTTPRequestHandler 默认把请求行写到 stderr；这里改为结构化脱敏事件。
        return

    def _body(self) -> bytes:
        """按 Content-Length 读取请求体，缺省为 0；输入本次请求，返回字节串。"""
        try:
            return self.rfile.read(int(self.headers.get("Content-Length", "0")))
        except (ValueError, OSError):
            return b""

    def _send_json(self, status: int, obj: dict[str, Any],
                   extra: dict[str, str] | None = None) -> None:
        """发送 JSON 响应；输入状态码、对象与可选附加头，无返回值。"""
        self._send_bytes(status, json.dumps(obj, separators=(",", ":")).encode("utf-8"),
                         {"Content-Type": "application/json", **(extra or {})})

    def _send_bytes(self, status: int, data: bytes,
                    extra: dict[str, str] | None = None) -> None:
        """发送原始字节响应并写入 Content-Length；不输出请求体或凭据。"""
        self.send_response(status)
        for key, val in (extra or {}).items():
            self.send_header(key, val)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        """按路径分派到 mock 处理函数；未知路径返回 404，不产生外部连接。"""
        path = urllib.parse.urlsplit(self.path).path
        state: MockState = self.server.mock_state  # type: ignore[attr-defined]
        body = self._body()
        dispatch = {
            "/oauth2/token": mock_oauth2_token,
            "/2/files/list_folder": mock_list_folder,
            "/2/files/list_folder/continue": mock_list_folder_continue,
            "/2/files/download": mock_download,
            "/2/files/upload": mock_upload,
            "/2/files/upload_session/start": mock_upload_session_start,
            "/2/files/upload_session/append_v2": mock_upload_session_append_v2,
            "/2/files/upload_session/finish": mock_upload_session_finish,
            "/2/files/move_v2": mock_move_v2,
        }
        handler = dispatch.get(path)
        if handler is None:
            emit_log("WARN", "mock.unknown", EXIT_ARG, f"unknown path {path}",
                     component=MOCK_COMPONENT)
            self._send_json(404, {"error_summary": "path/not_found/endpoint"})
            return
        try:
            handler(self, state, body)
        except Exception:
            # mock 内部异常只回 500 并记短句，不把 traceback 或请求头写入日志。
            emit_log("ERROR", "mock.error", EXIT_NET, f"handler failed on {path}",
                     component=MOCK_COMPONENT)
            self._send_json(500, {"error_summary": "internal_error"})


def start_mock(cfg: Config) -> tuple[ThreadingHTTPServer, MockState]:
    """在 127.0.0.1:<LOCAL_PORT> 启动 mock 并种入三个教学任务；返回 (server, state)。"""
    state = MockState()
    # 三个任务：ping 小回执、echo 大回执（触发上传会话）、download 时消失的告警样本。
    tasks = [
        ("task-01.json", {"task_id": "0f1e2d3c4b5a6978", "command": "ping"}),
        ("task-02.json", {"task_id": "1a2b3c4d5e6f7081", "command": "echo", "text": "A" * 6000}),
        ("task-03.json", {"task_id": "2b3c4d5e6f708192", "command": "ping"}),
    ]
    for name, task in tasks:
        path = cfg.inbox_dir + "/" + name
        state.files[path] = json.dumps(task, separators=(",", ":")).encode("utf-8")
    state.vanish_paths.add(cfg.inbox_dir + "/task-03.json")
    # 为降低触发分片上传的门槛，mock 默认把小/大上传分界降到 4096 字节。
    if cfg.upload_threshold == MAX_SINGLE_UPLOAD:
        cfg.upload_threshold = 4096
    server = ThreadingHTTPServer(("127.0.0.1", cfg.local_port), MockHandler)
    server.mock_state = state  # type: ignore[attr-defined]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, state


def run_mock(cfg: Config) -> None:
    """装配回环基址与内存假凭据，运行客户端并核对 mock 场景不变量；失败抛 E_VERIFY。"""
    cfg.dropbox_api_base = f"http://127.0.0.1:{cfg.local_port}"
    cfg.dropbox_content_base = f"http://127.0.0.1:{cfg.local_port}"
    cfg.dropbox_refresh_token = "MOCK_LOCAL_REFRESH"
    cfg.app_key = "MOCK_LOCAL_APP_KEY"
    cfg.app_secret = "MOCK_LOCAL_APP_SECRET"
    if cfg.max_polls == 0:
        cfg.max_polls = 3  # 覆盖 429/invalid_cursor 重试与两次空轮。
    server, state = start_mock(cfg)
    client = RequestsTransport(cfg)
    try:
        run_poll(client, cfg)
    finally:
        server.shutdown()
        server.server_close()
    required = ("oauth2_token", "http401", "http429", "invalid_cursor", "path_not_found",
                "list_folder", "list_folder/continue", "/2/files/download", "/2/files/upload",
                "upload_session/start", "upload_session/append_v2", "upload_session/finish",
                "/2/files/move_v2")
    missing = [name for name in required if state.events.get(name, 0) == 0]
    if missing:
        # 场景未全部触达说明链路未完整走通，不标成功。
        raise CardError(EXIT_VERIFY, "E_VERIFY", "mock scenario incomplete: " + ",".join(missing))
    emit_log("INFO", "mock.done", EXIT_OK,
             f"mock scenario ok events={len(required)} cursor_state={cfg.cursor_state}",
             secrets_list=client.secrets)


def main(argv: list[str]) -> int:
    """程序入口：合并配置、分派模式并统一捕获 CardError/标准异常，返回 D02 退出码 0–4。"""
    global active_config
    try:
        cfg = validate_config(load_config(parse_args(argv)))
        active_config = cfg
        emit_log("INFO", "config.loaded", EXIT_OK,
                 f"mode={cfg.mode} api={cfg.dropbox_api_base} content={cfg.dropbox_content_base} "
                 f"refresh_token=*** app_key=*** app_secret=*** "
                 f"inbox={cfg.inbox_dir} outbox={cfg.outbox_dir} done={cfg.done_dir}")
        if cfg.mode == "selftest":
            run_selftest(cfg)
            return EXIT_OK
        client = RequestsTransport(cfg)
        if cfg.mode == "mock":
            run_mock(cfg)
        else:
            run_poll(client, cfg)
        return EXIT_OK
    except CardError as exc:
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err=f"{exc.short}: {exc.detail}")
        return exc.code
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else EXIT_OK
    except KeyboardInterrupt:
        emit_log("INFO", "poll.stop", EXIT_OK, "interrupted; state preserved")
        return EXIT_OK
    except Exception:
        # 未预期异常不输出 traceback，避免泄漏请求头与凭据。
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception",
                 err="E_INTERNAL: unhandled error")
        return EXIT_NET


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
```
条件：见卡头前提；`--mock` 需要 `requests` 2.32+ 且 `<LOCAL_PORT>` 未被占用；`--run` 需要三项凭据已在当前会话环境变量中注入。
检测/噪声：`--mock` 在 `127.0.0.1` 上产生完整 OAuth2/API/内容域请求序列与 `mock.done`；`--run` 的对应请求发往配置的 Dropbox API/内容域，并被 Dropbox 审计日志与出口代理记录。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不连网络 | 0 | `E_OK` |
| `--selftest` | 纯内存断言路径边界、摘要、严格 JSON、任务解析、错误映射、退避解析与脱敏，输出 `self-check ok`；不导入 `requests`、不写文件 | 0 | `E_OK`（`selftest.ok`） |
| `--mock` 完整场景 | 回环跑通 `oauth2/token` → 401 刷新一次 → `list_folder` → 429 `Retry-After` → `invalid_cursor` 重建 → `download`/`content_hash` → `ping` 小上传 → `echo` 会话上传 → `move_v2` → `path/not_found` 跳过 → cursor 持久化；核对 13 类事件均触达 | 0 | `E_OK`（`mock.done`） |
| `--run` 正常轮询 | 按 `<CURSOR_STATE>` 增量列举并逐任务执行、上传、归档与持久化；达到 `--max-polls` 或 Ctrl+C 正常结束 | 0 | `E_OK`（`cursor.saved` / `poll.stop`） |
| 任意 API 返回 401 | 清除 access token、刷新一次并重放同一请求；第二次 401 或 `/oauth2/token` 拒绝 refresh token 即停止 | 4 | `E_AUTH`（`api.auth_retry` → `fatal`） |
| 任意 API 返回 429 | 读 `Retry-After`（缺省 5 秒、封顶 3600 秒）按 ≤2 秒切片退避，不推进 cursor；连续 30 轮未恢复退出 2 | 2（恢复则继续） | `E_RATE_LIMIT`（`api.rate_limited`） |
| `download` 返回 `path/not_found` | 记 `WARN` 并跳过该条目，继续处理同批后续任务，cursor 仍推进 | 持续运行 | `E_NOT_FOUND`（`task.missing`） |
| `/2/files/list_folder/continue` 返回 `invalid_cursor` | 记 `WARN`，丢弃旧 cursor 并从 `path=<INBOX_DIR>` 全量翻页重建；靠 `seen` 跳过已处理任务 | 持续运行 | `E_VERIFY`（`cursor.invalid` → `cursor.rebuilt`） |
| 下载或上传 `content_hash` 与本地 SHA-256 不符 | 立即中止该任务，不执行、不 `move_v2`、不推进 cursor | 3 | `E_VERIFY`（`fatal`） |
| 条目路径含 `..` 或越出 `<INBOX_DIR>`/`<OUTBOX_DIR>`/`<DONE_DIR>` | 告警并跳过该条目，不下载、不执行、不上传 | 持续运行 | `E_VERIFY`（`path.rejected`） |
| 任务 JSON 非法、`command` 非 `ping`/`echo`、`text` 超 12000 字符 | 记 `WARN` `task.rejected`，加入 `seen` 并保存 cursor，避免毒丸阻塞后续任务 | 持续运行 | `E_VERIFY` / `E_ARG`（`task.rejected`） |
| 403 或声明了禁用 scope（如 `sharing.*`、`account_info.read`、`files.permanent_delete`） | 启动前拒绝禁用 scope；运行期 403 直接中止轮询 | 4 或 1 | `E_PERM` / `E_ARG`（`fatal`） |
| 网络断开、DNS 失败、TLS 校验失败或 5xx | 指数退避 `2、4、8、16、30…` 秒；连续 8 次仍失败退出，不做 `verify=False` 降级 | 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` |
| `<CURSOR_STATE>` 已存在但损坏、非 JSON 或字段类型不符 | 启动读取时拒绝，绝不静默归零重放旧任务 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 显式 `--config` 不存在、JSON 有 BOM/重复键/`NaN`/非 UTF-8/超 1 MiB，或字段越界 | 发网络请求前终止：语法/编码类 `E_JSON(3)`，类型类 `E_VERIFY(3)`，格式/范围/缺失类 `E_ARG(1)` | 1 或 3 | `E_JSON` / `E_VERIFY` / `E_ARG`（`fatal`） |
| `--mock` 端口被占用或状态文件写入被拒 | 绑定或写入前/时退出，不发出外部请求 | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

以下观测点面向防守方，按 R-C2X-119 清单、D02/D03/D04 口径与 Dropbox API v2 事件语义整理；本卡证据状态为 `文档核对`，未在实机采集事件，具体规则名与阈值**写卡时回填**。Dropbox 是合法企业文件同步服务，任何单点指标（「访问 443」「列目录」）都不能单独定性，须结合应用身份、权限范围、周期、字节形态与主机进程综合判断。

### 1. Dropbox 审计日志中的应用连接、令牌刷新与文件操作

- **应用连接与授权范围**：Dropbox 团队/业务审计日志（事件与字段随套餐与导出接口版本变化）可记录第三方应用连接、OAuth2 授权与 refresh token 使用；重点核对测试应用的 `App Folder` 权限与 scopes 是否严格为 `files.content.read`、`files.content.write`、`files.metadata.read`。出现 `account_info.read`、`sharing.*`、`files.permanent_delete` 或 Full Dropbox 授权，即偏离本卡最小权限基线，应优先排查。对应 `path.rejected` 与配置层 scope 拒绝是本卡本地对照面。
- **令牌刷新与列目录**：`POST /oauth2/token`（`grant_type=refresh_token`）产生令牌刷新记录；随后 `POST /2/files/list_folder`（`path=""` 根目录与 `path=<INBOX_DIR>`）及周期性 `list_folder/continue`（`cursor`）是文件轮询的时间骨架。稳定的轮询间隔、连续 `has_more` 翻页、401 后紧接一次令牌刷新与请求重放，是可关联的序列特征；`invalid_cursor` 后出现一次全量列举是 cursor 重建线索。
- **下载、上传与移动**：`POST /2/files/download` 对应任务取回，`POST /2/files/upload` 或 `upload_session/start` + `append_v2` + `finish` 对应 `<OUTBOX_DIR>` 结果写入，`POST /2/files/move_v2` 对应 `<DONE_DIR>` 归档。同一 `task_id` 文件在 outbox 写入后极短时间被 move 到 done，且入站文件大小偏小而出站结果在会话模式下明显增大，是「文件轮询双向通道」的结构线索。审计事件的具体名称与字段映射按目标套餐实际导出核对，**写卡时回填**。

### 2. 出站到 Dropbox API/内容域与上传下载量

- **基址与 SNI**：真实环境出站走 TCP/443，TLS ClientHello 带 Dropbox API 与内容域各自的 SNI（具体域名由靶场在获准环境显式配置，本卡不写真实域名）。回环 `--mock` 只连 `127.0.0.1:<LOCAL_PORT>`，不产生外部 SNI。Zeek `ssl.log` 关注 `server_name`、`version`、`cipher`、`ja3`/`ja4`（视脚本启用情况），字段用法见 [Zeek 日志 README](../../../Zeek日志/README.md)。
- **字节形态与非浏览器 TLS 栈**：本卡设置 `User-Agent: cskf-dropbox-lab/1.0` 便于靶场归因，真实第三方脚本常保留 `python-requests/2.x` 或自定义 UA；UA 可任意伪造，只作辅助过滤。Python `requests`（urllib3/OpenSSL）的 JA3/JA4 与浏览器不同，可用 JA4/JA3 聚合同一主机上的非浏览器 HTTPS 客户端；`Zeek conn.log` 的 `orig_bytes`、`resp_bytes`、`duration` 可按目的域区分「短小列目录请求」与「内容域大块上传/下载」。上传下载量的尖峰与 `upload_session` 分片数成正比，可结合 `Dropbox-API-Arg` 中的路径前缀（受控 TLS 代理解密后可见）核对。
- **周期与异常码**：TLS 解密代理或出口日志可见 `/2/files/list_folder`、`/2/files/list_folder/continue`、`/oauth2/token`、`/2/files/download`、`/2/files/upload`、`/2/files/upload_session/*`、`/2/files/move_v2` 的路径序列；`401`、`429` 与紧随的退避窗口是明确的异常观测点。URI 与请求头不得明文入库含凭据内容，入库前需脱敏 `Authorization` 与表单体。Zeek HTTP 字段见 [ZeekHTTP 请求响应字段说明](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)，连接统计见 [Zeek 连接方向与计数](../../../Zeek日志/Zeek连接方向与计数/说明.md)。

### 3. 401/429、权限范围与主机侧关联

- **401 与 429**：401 说明 access token 过期或吊销，客户端刷新一次后重放；频繁 401 可能表示凭据被并行消费者或密钥轮换打断。429 带 `Retry-After` 形成静默退避，连续出现通常意味着同一测试应用被多实例高频轮询。两类状态码在代理日志、Dropbox 审计与本卡 `api.auth_retry`/`api.rate_limited` 中可时间戳对齐。
- **应用权限范围与越界尝试**：App Folder 之外的路径（如 `path/not_found` 对应应用专属目录外的目标、`sharing.*`/`files.permanent_delete` 等 scope 调用）在服务端会被拒绝并留下审计记录；本卡 `path.rejected` 与启动前 scope 拒绝给出本地对照。合规测试应用的 App Folder 根与 `<INBOX_DIR>`/`<OUTBOX_DIR>`/`<DONE_DIR>` 路径集合固定，偏离该集合的连续尝试值得关注。
- **主机侧遥测**：`<CURSOR_STATE>` 的临时文件写入与原子替换对应 Sysmon 11（FileCreate）与 Linux auditd `openat`/`rename`；出站连接对应 Sysmon 3（Network Connect，`DestinationPort=443`）与 Sysmon 22（DnsQuery，回环 mock 不触发外部 DNS）。凭据经 `CSKF_*` 注入，因此正常命令行不含明文令牌（Sysmon 1 / 安全日志 4688 可核对）；若进程环境块被读取，Linux `auditd` 对 `/proc/<pid>/environ` 的 `openat` 或 Windows Sysmon 10（ProcessAccess）可提供线索。字段与采集配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **ATT&CK 与库内检测资料回填**：对应 `T1102.002`（Web Service: Bidirectional Communication，经第三方云文件服务在同一通道完成指令下发与结果回传）与 `T1567.002`（Exfiltration Over Web Service: Exfiltration to Cloud Storage，经云存储上传结果数据），编号与名称出处见文末官方表。库内衔接资料：[C2 流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[网络检测与协议日志/检测映射.md](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。本卡目前没有专属入库 Sigma/Suricata 规则，专用规则 ID 与阈值**写卡时回填**；常见误报包括企业正常的 Dropbox 同步客户端、CI 工件上传与备份脚本，需结合应用 ID、scope、进程身份与目录前缀排除。

## 清理与回滚

本卡编写过程未运行 `--run`/`--mock`、未创建 Dropbox 测试应用、未写本地状态文件；以下步骤供读者在隔离靶场实际执行后回滚。本卡不执行 shell 命令、不改注册表、不建服务或计划任务，系统改动面仅限于运行目录状态文件、临时环境变量、网络连接及测试应用自身的授权与文件。

1. **停止进程与回环端口**：`--run` 或 `--mock` 终端按 `Ctrl+C`（捕获后以退出码 0 结束并保留 `<CURSOR_STATE>`）；核对自建 Python 进程已退出（Linux `pgrep -af dropbox_poll.py`，只结束自己启动的进程；Windows 用 `Get-CimInstance Win32_Process` 按命令行核对）。复验 mock 端口不再监听：`ss -ltnp | grep ':<LOCAL_PORT> '`（Linux）或 `netstat -ano | findstr ":<LOCAL_PORT>"`（Windows）应无 `127.0.0.1:<LOCAL_PORT>` 的 LISTEN 项。
2. **清理本地状态与临时文件**：确认路径确属本次实验后，删除 `<CURSOR_STATE>`（默认 `./state/dropbox-cursor.json`）及其父目录、未入库的临时 `cskf.json`、`python3 -m py_compile` 生成的 `__pycache__/`、调用方重定向的 `stderr` 日志，以及含未脱敏请求头的抓包或代理导出副本。下次实验若要验证首次全量列举，必须先删旧 `<CURSOR_STATE>`。
3. **清理会话环境变量**：只清理当前测试 shell 内临时设置的变量，不写入用户级/系统级持久环境变量：
   - Bash：`unset CSKF_DROPBOX_REFRESH_TOKEN CSKF_APP_KEY CSKF_APP_SECRET CSKF_DROPBOX_API_BASE CSKF_DROPBOX_CONTENT_BASE CSKF_INBOX_DIR CSKF_OUTBOX_DIR CSKF_DONE_DIR CSKF_CURSOR_STATE CSKF_CONFIG CSKF_LOCAL_PORT CSKF_LOG_LEVEL`
   - PowerShell（当前会话）：`Remove-Item Env:CSKF_DROPBOX_REFRESH_TOKEN,Env:CSKF_APP_KEY,Env:CSKF_APP_SECRET,Env:CSKF_DROPBOX_API_BASE,Env:CSKF_DROPBOX_CONTENT_BASE,Env:CSKF_INBOX_DIR,Env:CSKF_OUTBOX_DIR,Env:CSKF_DONE_DIR,Env:CSKF_CURSOR_STATE,Env:CSKF_CONFIG,Env:CSKF_LOCAL_PORT,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`
   - 复验：`env | grep '^CSKF_'`（Bash）或 `Get-ChildItem Env:CSKF_*`（PowerShell）确认无残留。
4. **Dropbox 测试应用与文件回滚**：在测试应用控制台吊销 refresh token、撤销应用对测试账号的授权并删除测试应用；在 App Folder 中清空 `<INBOX_DIR>`、`<OUTBOX_DIR>`、`<DONE_DIR>` 内的测试任务与结果文件（本卡不调用删除端点，须由测试方在控制台或测试客户端清理），必要时删除整个测试应用文件夹；复核应用权限仍为 App Folder 且 scopes 未扩大。若使用专用测试账号，实验结束后停用或按靶场策略回收。
5. **代理、证书与快照回滚**：若为观察 `Dropbox-API-Arg` 与路径序列启用了受控 TLS 解密代理或向测试环境信任库导入了自签测试 CA，实验结束后按备份恢复代理策略与信任库，删除临时测试 CA 私钥与证书副本；恢复 `HTTP_PROXY`/`HTTPS_PROXY` 等会话设置。一次性虚拟机可直接恢复快照，再用 `python3 dropbox_poll.py --selftest` 验证脚本本身可离线运行（退出 0、输出 `self-check ok`）。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡卡头 7 字段、分段、构建/校验与收尾四节约定）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符四层注入、JSON Lines 字段与脱敏、退出码 0–4 与错误短码、依赖版本基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-119 需求行；本次按限制只写卡文件，未改 README 与交接表）。
- 同目录对照卡：[Graph邮件与OneDrive轮询](Graph邮件与OneDrive轮询.md)（OAuth2 与最小权限）、[TelegramBot轮询通道](TelegramBot轮询通道.md)（游标持久化与日志脱敏写法）、[Discord网关与Webhook通道](Discord网关与Webhook通道.md)；隔离与检测衔接：[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[C2 流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[网络检测与协议日志/检测映射.md](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[ZeekHTTP 请求响应字段说明](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)。以上库内链接均用于方法与字段对照，不代表已有 Dropbox 专用成品规则。

### 官方文档与标准（静态核对，整理日期 2026-12-23）

本卡依据 R-C2X-119 交接契约、Dropbox API v2 与 OAuth2 公开接口语义及下列公开文档静态核对；编写时未联网抓取新页面快照、未注册测试应用、未实测调用，页面具体版本号以官方站点当前发布为准。

| 标题 | 发布者 | 原始地址 | 核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| Dropbox API v2 — OAuth2 / `/oauth2/token` | Dropbox | <https://www.dropbox.com/developers/documentation/http/documentation> | `grant_type=refresh_token`、`client_id`、`client_secret`、`refresh_token` 表单换 `access_token`/`expires_in`，短期令牌刷新语义 | 文档以官方站点条款为准（仅引用接口事实，未复制正文） |
| Dropbox API v2 — `files/list_folder` / `list_folder/continue` | Dropbox | <https://www.dropbox.com/developers/documentation/http/documentation> | `path`、`recursive`、`include_deleted`、`limit`、`entries`、`cursor`、`has_more` 与 `invalid_cursor` 错误语义 | 同上 |
| Dropbox API v2 — `files/download` / `files/upload` / `files/upload_session` / `files/move_v2` | Dropbox | <https://www.dropbox.com/developers/documentation/http/documentation> | `Dropbox-API-Arg`/`Dropbox-API-Result` 头、`content_hash`（SHA-256）、单请求上限与 `start`/`append_v2`/`finish` 三段式、`move_v2` 参数 | 同上 |
| Dropbox App Folder 与 OAuth Scopes | Dropbox | <https://www.dropbox.com/developers/apps> | App Folder 仅访问应用专属目录；`files.content.read`、`files.content.write`、`files.metadata.read` 与禁用 scope 的最小权限原则 | 同上 |
| Python 3.11 Documentation | Python Software Foundation | <https://docs.python.org/3.11/> | `http.server`、`json`（`object_pairs_hook`/`parse_constant`）、`hashlib`/`hmac`、`urllib.parse`、`tempfile`/`os.replace` | PSF License |
| Requests Documentation | Python Software Foundation / Kenneth Reitz 等 | <https://requests.readthedocs.io/> | `Session` 连接池复用、`timeout=(connect, read)` 元组、`allow_redirects=False`、`trust_env` 与异常字符串含 URL 的风险 | Apache-2.0 |
| RFC 8259 / RFC 9110 / RFC 6585 | IETF | <https://www.rfc-editor.org/rfc/rfc8259> ；<https://www.rfc-editor.org/rfc/rfc9110> ；<https://www.rfc-editor.org/rfc/rfc6585> | JSON 语法、HTTP 状态码语义、429 Too Many Requests 与 `Retry-After` | IETF Trust 相关许可（仅引用标准编号与事实） |
| MITRE ATT&CK：T1102.002 Web Service: Bidirectional Communication；T1567.002 Exfiltration Over Web Service: Exfiltration to Cloud Storage | The MITRE Corporation | <https://attack.mitre.org/techniques/T1102/002/> ；<https://attack.mitre.org/techniques/T1567/002/> | 双向 Web 服务通信与向云存储外传数据的 technique 编号与名称 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写）。`requests` 作为外部依赖以其原许可 Apache-2.0 使用，本卡未复制或并入其源码；Dropbox 产品名称、API 方法名与头名、Python、MITRE ATT&CK 编号与 RFC 编号归各自发布方所有，仅作出处标注与协议事实说明。卡内所有地址仅为 `127.0.0.1` 回环示例，所有任务 ID、目录前缀、摘要前缀、时间戳与令牌形态均为虚构或内存派生值，不含真实域名、公网 IP、令牌、密钥与凭据。
取得日期：2026-12-23。
