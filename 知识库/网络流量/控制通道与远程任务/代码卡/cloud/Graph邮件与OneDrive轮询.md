# Microsoft Graph 邮件/OneDrive 轮询通道（测试租户应用注册与最小权限）（R-C2X-115）
语言/运行时：Python 3.11+（单文件 `graph_mail_onedrive_poll.py`；`--selftest`/`--mock` 仅标准库，`--run` 证书断言另需 `cryptography` 42+） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python；回环 mock 仅绑定 `127.0.0.1`） ｜ 依赖与版本：Python 3.11+ 标准库（`urllib.request`、`ssl`、`http.server`、`json`、`hashlib`）；`cryptography` 42+（仅 `--run` 读取测试私钥做 RS256 客户端断言，`python3 -m pip install "cryptography>=42"`） ｜ 前提与权限：仅隔离靶场与 Microsoft 365 测试租户；Entra 应用只授应用权限 `Mail.ReadWrite`、`Mail.Send`、`Sites.Selected`，不授 `User.Read.All`、`Files.ReadWrite.All` 等租户级权限；Exchange `ApplicationAccessPolicy` 限定到只含 `<MAILBOX>` 的测试邮件组，OneDrive 仅对 `<SITE_ID>` 授予写权限；测试证书入密钥库，私钥 PEM 路径经 `CSKF_CERT_KEY_FILE` 注入；对 `<STATE_FILE>` 目录有读写权限 ｜ 动作：`POST <ENTRA_TOKEN_BASE>/<TENANT_ID>/oauth2/v2.0/token`（`grant_type=client_credentials`，优先 `client_assertion` 证书，`scope=<GRAPH_BASE>/.default`，缓存令牌）→ 邮件 delta + `$filter=receivedDateTime gt <LAST_TS>` 读 `X-Task-Id` 与正文 → 执行 → `sendMail` 回传并保存 `@odata.deltaLink`；OneDrive 列目录/下载 → 小文件 PUT、大文件 `createUploadSession` 分片 → `eTag` 去重，401 刷新一次，429 读 `Retry-After` ｜ 占位符：`<ENTRA_TOKEN_BASE>`、`<GRAPH_BASE>`、`<TENANT_ID>`、`<CLIENT_ID>`、`<CERT_THUMBPRINT>`、`<MAILBOX>`、`<FOLDER>`、`<SITE_ID>`、`<CHANNEL_DIR>`、`<LAST_TS>`、`<STATE_FILE>`、`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-115 的单文件 Python 实现，源文件为 `graph_mail_onedrive_poll.py`（UTF-8 无 BOM），面向防守方与靶场学习者，演示「Entra 证书断言取令牌 → Graph 邮件 delta/sendMail、OneDrive `eTag` 去重/分片上传」的完整链路与观测面。

- **只触达回环或测试租户。** `<ENTRA_TOKEN_BASE>`/`<GRAPH_BASE>` 默认指向 `http://127.0.0.1:8080` 回环；源码与配置示例不写真实 Entra/Graph 域名、公网 IP、真实租户/客户端 ID、证书指纹或邮箱。明文 `http` 仅限 `127.0.0.1`、`::1`、`localhost`；真实测试租户由测试方显式配置 HTTPS 基址。
- **证书优先。** 有证书签名器即构造 `client_assertion`（RS256 JWT，`x5t` 为 SHA-1 指纹字节的 base64url），不使用 secret；`CSKF_CLIENT_SECRET` 仅在不提供证书且显式 `--allow-client-secret` 时生效。私钥路径与 secret 只走环境变量，不提供命令行参数与 JSON 字段。
- **不执行系统命令。** 任务只解析并返回教学回执：`ping`→`pong`，`echo` 回显 ≤8192 字符；不调用 shell/子进程/`eval`。邮件正文只读 `bodyPreview`（约 255 字符），长任务走 OneDrive。`sendMail` 设 `saveToSentItems=false` 但不消除服务端 `Send` 审计。
- **最小权限。** 只授 `Mail.ReadWrite`、`Mail.Send`、`Sites.Selected`；Exchange 策略限定到只含 `<MAILBOX>` 的测试组，OneDrive 只对 `<SITE_ID>` 授权；不演示申请或同意租户级权限。
- **TLS 不降级。** `--run` 使用系统 CA 与 `ssl.create_default_context()`，无 `verify=False` 开关；`/content` 302 只允许 HTTPS 或回环目标且不转发 `Authorization`。
- **证据状态 `文档核对`。** 按 Entra ID / Microsoft Graph 公开语义、D02 约定与 Python 3.11 文档静态编写；未安装依赖、未运行 `--selftest`/`--mock`、未连接真实租户，不写成 `靶场实测`。

本卡不使用自研 D03 信封或 D04 `/poll`、`/result`；配置注入、JSON Lines 日志、退出码沿用 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），格式沿用 [数据契约](../../../../../项目文档/数据契约.md)，写法遵循 [写作规范](../../../../../项目文档/写作规范.md)。对照卡：[TelegramBot轮询通道.md](TelegramBot轮询通道.md)、[HTTP接触点服务.md](../caldera/HTTP接触点服务.md) 与 [控制通道审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **证书断言取令牌。** 表单含 `client_id`、`scope=<GRAPH_BASE>/.default`、`grant_type=client_credentials`；证书方式另带 `client_assertion_type=urn:ietf:params:oauth:client-assertion-type:jwt-bearer` 与 `client_assertion`。JWT 头 `alg=RS256`、`typ=JWT`、`x5t=base64url(SHA-1 指纹 20 字节)`；载荷 `aud` 等于令牌端点 URL、`iss`/`sub` 等于 `client_id`、`jti` 唯一、`nbf=iat-60`、`exp=iat+600`。应用权限只能走 `/.default`；证书未上传或指纹不符时令牌端点返回 401 `invalid_client`，本卡按 `E_AUTH` 退出 4，不改试 secret。
2. **策略限制与最小权限。** 应用注册默认可访问租户所有邮箱，必须把服务主体放入只含 `<MAILBOX>` 的测试邮件组后执行 `New-ApplicationAccessPolicy -AppId <CLIENT_ID> -PolicyScopeGroupId <测试组> -AccessRight RestrictAccess`，并用 `Test-ApplicationAccessPolicy` 验证目标允许、其他邮箱拒绝；策略生效有延迟。`Sites.Selected` 只对 `<SITE_ID>` 授予写权限，不授 `Files.ReadWrite.All`；权限或策略变更会出现在 Exchange 管理审计与 Entra 同意记录中。
3. **邮件 delta 与分页。** 首轮 `GET /users/<MAILBOX>/mailFolders('<FOLDER>')/messages/delta?$select=subject,bodyPreview,internetMessageHeaders,receivedDateTime&$filter=receivedDateTime gt <LAST_TS>`；沿 `@odata.nextLink` 翻完所有页后才保存 `@odata.deltaLink`，下轮直接使用该链接（不再拼 `$filter`）。`$select` 必须含 `internetMessageHeaders` 才有 `X-Task-Id`；带 `@removed` 的项跳过；deltaLink 保存前重放由 `processed` 去重。`$filter` 与 delta 组合在部分端点上的支持以测试租户为准，400 时先核对文档/字段，不要改读全量或放宽权限。
4. **`X-Task-Id` 与正文。** 头名大小写不敏感，值须为 16 位小写十六进制；缺头记 `mail.filtered` 跳过，格式非法或正文非 JSON/不支持命令记 `mail.rejected` 跳过（不阻塞后续消息、不重试毒丸）。正文仅接受 `{"command":"ping"}` 或 `{"command":"echo","text":"..."}`；结果以 `POST /users/<MAILBOX>/sendMail` 回传（`toRecipients` 指向测试邮箱、`contentType=Text`、`saveToSentItems=false`），202 为成功。
5. **OneDrive 列表、eTag 与下载重定向。** `GET /sites/<SITE_ID>/drive/root:/<CHANNEL_DIR>:/children?$select=name,eTag,lastModifiedDateTime,size` 只处理 `file` facet、无 `folder`、名称匹配 `task-<16hex>.json` 的项；`<STATE_FILE>` 的 `etags[name]` 相同则跳过，不重复下载。`/content` 在真实 Graph 常返回 302，客户端禁自动重定向后手动跟随且只允许 HTTPS/回环、不转发 Bearer；下载后 `tid` 必须与文件名一致。
6. **小文件与上传会话。** 结果写 `outbox/result-<tid>.json`：不超过阈值（默认 4 MiB）直接 `PUT .../outbox/<FILE>:/content`；超过时 `POST .../outbox/<FILE>:/createUploadSession`（`{"item":{"@microsoft.graph.conflictBehavior":"replace"}}`），取 `uploadUrl` 后分片 PUT（不带 `Authorization`），头 `Content-Range: bytes <start>-<end>/<total>`，分片为 320 KiB 整数倍（`327680`），中间 202、最后 200/201。失败尽力 `DELETE uploadUrl` 取消会话且不更新状态。
7. **401/429 与状态保存。** 每个 Graph 请求带 Bearer；401 只刷新一次令牌并重放，403 归 `E_PERM`，404 归 `E_NOT_FOUND`，429 读 `Retry-After`（秒或 HTTP-date，封顶 3600 秒）休眠后重试最多 4 次，5xx 归 `E_INTERNAL`，TLS 失败归 `E_VERIFY`。`<STATE_FILE>` 保存 `delta_link`、`last_ts`、`processed`（每通道最多 512 个 ID）与 `etags`，同目录临时文件 + `fsync` + `os.replace` 原子写；每任务成功后立即保存，轮末保存 deltaLink。日志只含方法、去查询串路径、状态码与耗时，令牌/断言/secret 经 `SECRETS` 替换。

## 配置、占位符与日志

占位符只列本卡用到的项；`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 沿用 D02 第 2 节，其余 11 个按 D02 相同四层规则在卡内声明（D02/D18 总表由维护者合并）。`CSKF_CERT_KEY_FILE` 与 `CSKF_CLIENT_SECRET` 是运行时 secret 环境变量，不是占位符，不接受命令行与 JSON。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<ENTRA_TOKEN_BASE>` | url，默认 `http://127.0.0.1:8080` | `entra_token_base` | `CSKF_ENTRA_TOKEN_BASE` | `--entra-token-base` | 令牌端点基址，只有 scheme+host[:port]，无路径/查询/片段；明文 http 仅限回环 |
| `<GRAPH_BASE>` | url，默认 `http://127.0.0.1:8080/v1.0` | `graph_base` | `CSKF_GRAPH_BASE` | `--graph-base` | Graph 基址（可带路径前缀），末尾无 `/`；`scope` 取其加 `/.default`；deltaLink/nextLink 须同源 |
| `<TENANT_ID>` | GUID，默认 `11111111-1111-1111-1111-111111111111` | `tenant_id` | `CSKF_TENANT_ID` | `--tenant-id` | 测试租户 ID，仅合成值 |
| `<CLIENT_ID>` | GUID，默认 `22222222-2222-2222-2222-222222222222` | `client_id` | `CSKF_CLIENT_ID` | `--client-id` | 应用注册客户端 ID；JWT `iss`/`sub` 与表单同值 |
| `<CERT_THUMBPRINT>` | 40 位十六进制，默认 `00112233445566778899AABBCCDDEEFF00112233` | `cert_thumbprint` | `CSKF_CERT_THUMBPRINT` | `--cert-thumbprint` | 测试证书 SHA-1 指纹（非私钥）；JWT `x5t` 为其字节的 base64url |
| `<MAILBOX>` | 邮箱，默认 `cskf-lab@lab.test` | `mailbox` | `CSKF_MAILBOX` | `--mailbox` | 测试邮箱；Exchange 策略限定到只含它的邮件组；用于 delta 与 sendMail |
| `<FOLDER>` | string，默认 `Inbox` | `folder` | `CSKF_FOLDER` | `--folder` | 文件夹显示名，1–128 字符，不含单引号与控制字符 |
| `<SITE_ID>` | string，默认 `lab.test,33333333-3333-3333-3333-333333333333,44444444-4444-4444-4444-444444444444` | `site_id` | `CSKF_SITE_ID` | `--site-id` | 测试 SharePoint 站点 ID；`Sites.Selected` 只对该站点授权 |
| `<CHANNEL_DIR>` | string，默认 `cskf-lab-channel` | `channel_dir` | `CSKF_CHANNEL_DIR` | `--channel-dir` | 通道目录（允许 `/` 子路径，禁 `..` 与首尾 `/`）；结果写其下 `outbox/` |
| `<LAST_TS>` | RFC 3339 UTC，默认 `2026-01-01T00:00:00Z` | `last_ts` | `CSKF_LAST_TS` | `--last-ts` | 首次 delta 的 `$filter=receivedDateTime gt <LAST_TS>` 起点，须带时区 |
| `<STATE_FILE>` | path，默认 `./state/graph-channel-state.json` | `state_file` | `CSKF_STATE_FILE` | `--state-file` | 持久化 deltaLink/last_ts/processed/etag；≤260 字符、禁 NUL 与 `..`；损坏退出 3 |
| `<LOCAL_PORT>` | uint16，默认 `8080` | `local_port` | `CSKF_LOCAL_PORT` | `--local-port` | 仅 `--mock` 使用：mock 绑定 `127.0.0.1` 的端口，冲突按 `E_PERM` |
| `<CONFIG_FILE>` | path，默认 `./cskf.json` | —（入口） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；显式指定但不存在退出 1（`--selftest` 不读盘） |
| `<LOG_LEVEL>` | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于阈值不写 |

本卡自有开关：`--run`（连接配置基址）、`--mock`（回环 mock，纯标准库）、`--selftest`（纯标准库内存自检）三选一，未选按 `E_ARG` 退出 1；另有 `--max-polls <N>`（0 表示 `--run` 持续轮询，`--mock` 默认 2）、`--poll-interval <SEC>`（1–86400，默认 30，mock 用 0）、`--allow-client-secret` 与 `--help`。合并顺序严格为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码默认值」。CLI 语法/范围/格式错、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；JSON/环境变量类型解析失败退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`）。未知 JSON 字段忽略并在 `config.loaded` 记 WARN 数量，不打印键名或值。

隔离靶场 `cskf.json` 示例（合法 JSON，全部为合成值；不含 secret）：

```json
{
  "entra_token_base": "http://127.0.0.1:8080",
  "graph_base": "http://127.0.0.1:8080/v1.0",
  "tenant_id": "11111111-1111-1111-1111-111111111111",
  "client_id": "22222222-2222-2222-2222-222222222222",
  "cert_thumbprint": "00112233445566778899AABBCCDDEEFF00112233",
  "mailbox": "cskf-lab@lab.test",
  "folder": "Inbox",
  "site_id": "lab.test,33333333-3333-3333-3333-333333333333,44444444-4444-4444-4444-444444444444",
  "channel_dir": "cskf-lab-channel",
  "last_ts": "2026-01-01T00:00:00Z",
  "state_file": "./state/graph-channel-state.json",
  "local_port": 8080,
  "log_level": "INFO",
  "poll_interval": 30,
  "max_polls": 0
}
```
条件：仅在隔离靶场临时目录使用；测试私钥由 `CSKF_CERT_KEY_FILE` 注入且权限仅当前用户可读，使用后删除配置与状态文件，不提交入库。可用 `jq -e . cskf.json >/dev/null` 校验语法。
检测/噪声：读取本地配置不产生网络流量；secret 若误写入 JSON 落盘，备份或文件内容扫描可能看到明文，故本卡强制其只走环境变量。

邮件任务：邮件头 `X-Task-Id: 0f1e2d3c4b5a6978`，正文预览为单行 JSON `{"command":"ping"}` 或 `{"command":"echo","text":"graph lab ok"}`。OneDrive 任务：`<CHANNEL_DIR>/task-<tid>.json`，内容 `{"tid":"1a2b3c4d5e6f7081","command":"echo","text":"drive lab ok"}`，文件名与 `tid` 一致；结果写 `outbox/result-<tid>.json`。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：`ts`（UTC 毫秒带 `Z`）、`level`、`component`（固定 `graphpoll`）、`event`、`session_id`（`""`）、`task_id`、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`；单行 ≤4 KiB。主要事件：`config.loaded`、`token.issued`、`token.rate_limited`、`http.request`（DEBUG）、`http.auth_refresh`、`http.rate_limited`、`mail.filtered`/`file.filtered`（DEBUG）、`mail.rejected`/`file.rejected`、`task.recv`、`task.done`、`result.sent`、`upload.simple`、`upload.session`、`upload.chunk`、`upload.cancel`、`poll.tick`、`poll.done`、`poll.stop`、`mock.done`、`selftest.ok`、`fatal`。示例（时间戳与数值为虚构）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"graphpoll","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"mode=mock graph_base=http://127.0.0.1:8080/v1.0 mailbox=cskf-lab@lab.test folder=Inbox poll_interval=0 max_polls=2 auth_mode=mock_assertion"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"graphpoll","event":"token.issued","session_id":"","task_id":"","rc":0,"msg":"access token cached mode=cert_assertion expires_in=3600"}
{"ts":"2026-12-23T08:00:00.150Z","level":"WARN","component":"graphpoll","event":"http.rate_limited","session_id":"","task_id":"","rc":2,"msg":"HTTP 429; sleep Retry-After=1.0s before retry 1/4","err":"E_RATE_LIMIT: retry_after=1.0s"}
{"ts":"2026-12-23T08:00:01.250Z","level":"INFO","component":"graphpoll","event":"task.recv","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"mail task accepted command=ping","bytes":20}
{"ts":"2026-12-23T08:00:01.260Z","level":"INFO","component":"graphpoll","event":"result.sent","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"sendMail accepted status=202 saveToSentItems=0 bytes=112","bytes":112}
{"ts":"2026-12-23T08:00:01.300Z","level":"INFO","component":"graphpoll","event":"upload.chunk","session_id":"","task_id":"1a2b3c4d5e6f7081","rc":0,"msg":"upload session chunk 1/2 start=0 end=1023 total=1650 status=202","bytes":1024}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的临时文件，用完删除、不提交；可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录而非 Entra/Exchange/SharePoint 租户遥测；行内不含 `Authorization`、令牌、断言、secret、邮件正文或带查询串的 delta/upload 链接。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`--mock` 场景通过；`--run` 达到 `--max-polls` 或 Ctrl+C（已保存状态保留） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未选/多选运行模式；未知参数/缺值；误传 secret 类命令行参数；run 缺证书且未显式允许 secret；占位符格式/范围/URL/GUID/指纹/时间/路径非法；显式配置不存在；Graph 404 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 网络/超时；令牌端点或 Graph 429 重试耗尽；Graph 5xx、分页超上限、状态写失败、未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | 配置/状态 JSON 非法（`E_JSON`）；类型不符、TLS 失败、令牌/JWT/任务/状态结构校验失败、URL 非同源、缺 `cryptography` 或私钥解析失败、mock 不变量失败（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | 令牌端点或 Graph 401 刷新后仍失败（`E_AUTH`）；Graph 403/策略拒绝/站点权限不足；配置/私钥/状态读写被拒；mock 端口绑定失败（`E_PERM`） |

构建：`python3 -m py_compile graph_mail_onedrive_poll.py`（Python 3.11+；仅标准库检查 16 段拼合语法，不要求 `cryptography`；生成的 `__pycache__/` 用后删除、不提交；Windows 可用 `python -m py_compile`）。

校验：`python3 graph_mail_onedrive_poll.py --selftest`（纯标准库离线自检：不导入 `cryptography`、不联网、不读写磁盘、不需要证书；预期 `stdout` 输出 `self-check ok`、`stderr` 含 `selftest.ok` 且无令牌/secret原文、退出码 0；本卡未在编写环境运行，证据状态为 `文档核对`）。回环实验：`python3 graph_mail_onedrive_poll.py --mock --log-level DEBUG`（仅连 `127.0.0.1:<LOCAL_PORT>`，内存状态，约 1 秒 429 退避后打印 `mock ok: ...`，不写 `<STATE_FILE>`）。

## 代码单元

源码按职责分为 16 段，文件名 `graph_mail_onedrive_poll.py`；每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉块首标注段号的 `#` 注释即可，保留为普通注释也能运行）即得完整单文件程序；段边界落在常量、类或函数边界，同一函数不跨块。

### 1. 文件头、导入、常量与受控错误类型

本段给出模块说明、标准库顶层导入、D02 退出码、协议与安全常量、`CardError` 与 `SecretBox`。顶层不导入 `cryptography`，保证 `--selftest`/`--mock` 在纯标准库环境可运行。

以下为 `graph_mail_onedrive_poll.py` 第 1/16 段。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# graph_mail_onedrive_poll.py 第 1/16 段：文件头、导入、常量与受控错误类型
"""Microsoft Graph 邮件/OneDrive 轮询通道（R-C2X-115，仅隔离靶场教学）。

模式：--selftest 纯标准库离线自检；--mock 回环 mock 租户；--run 连接配置的测试租户。
安全边界：默认回环；任务仅 ping/echo 回执；令牌/断言/secret 经 SecretBox 脱敏。
"""
from __future__ import annotations

import base64
import contextlib
import email.utils
import hashlib
import io
import json
import os
import re
import socket
import ssl
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional

# D02 第 5.1 节退出码：0 成功、1 参数、2 网络/远端不可用、3 校验/解析、4 权限/鉴权。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# D02 日志组件短名与级别阈值；默认 INFO=1。
COMPONENT = "graphpoll"
LEVEL_NUM = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
MAX_CONFIG_BYTES = 1024 * 1024   # 配置与状态文件读取上限 1 MiB
STATE_PATH_MAX = 260             # D02 path 长度上限
MAX_ECHO_CHARS = 8192            # 教学 echo 最大输出字符数
MAX_PROCESSED_IDS = 512          # 每通道保留的已处理 task_id 上限
UPLOAD_CHUNK_SIZE = 320 * 1024   # Graph 分片上传要求 320 KiB 整数倍
UPLOAD_SESSION_THRESHOLD = 4 * 1024 * 1024  # 超过 4 MiB 走 createUploadSession
ASSERTION_LIFETIME_SEC = 600     # 证书断言 JWT 有效期上限（10 分钟）
ASSERTION_CLOCK_SKEW_SEC = 60    # nbf 回拨容忍时钟偏差
TOKEN_REFRESH_SKEW_SEC = 60      # 令牌到期前 60 秒主动刷新
MAX_429_RETRIES = 4              # 单请求 429 重试上限，耗尽归 E_RATE_LIMIT
MAX_RETRY_AFTER_SEC = 3600.0     # Retry-After 单次安全上限
MAX_DELTA_PAGES = 20             # 单轮 delta 翻页上限，防异常 nextLink 循环
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}

# 格式校验：GUID、40 位十六进制 SHA-1 指纹、邮箱、文件夹名、站点 ID、通道目录、任务 ID、文件名与 Content-Range。
GUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
THUMBPRINT_RE = re.compile(r"^[0-9A-Fa-f]{40}$")
MAILBOX_RE = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,}$")
FOLDER_RE = re.compile(r"^[A-Za-z0-9 _.:-]{1,128}$")
SITE_ID_RE = re.compile(r"^[A-Za-z0-9.,_-]{1,256}$")
CHANNEL_DIR_RE = re.compile(r"^[A-Za-z0-9._/-]{1,128}$")
TID_RE = re.compile(r"^[0-9a-f]{16}$")
TASK_FILE_RE = re.compile(r"^task-([0-9a-f]{16})\.json$")
CONTENT_RANGE_RE = re.compile(r"^bytes (\d+)-(\d+)/(\d+)$")

# 允许-list 的 Graph 选择字段；邮件必须取 internetMessageHeaders 才有 X-Task-Id。
GRAPH_SELECT_MAIL = "subject,bodyPreview,internetMessageHeaders,receivedDateTime"
GRAPH_SELECT_DRIVE = "name,eTag,lastModifiedDateTime,size"

# 第 4 层默认值（对应 D02 默认宏层）：只指向回环或合成示例，不含真实地址、租户、邮箱与凭据。
DEFAULT_ENTRA_TOKEN_BASE = "http://127.0.0.1:8080"
DEFAULT_GRAPH_BASE = "http://127.0.0.1:8080/v1.0"
DEFAULT_TENANT_ID = "11111111-1111-1111-1111-111111111111"
DEFAULT_CLIENT_ID = "22222222-2222-2222-2222-222222222222"
DEFAULT_CERT_THUMBPRINT = "00112233445566778899AABBCCDDEEFF00112233"
DEFAULT_MAILBOX = "cskf-lab@lab.test"
DEFAULT_FOLDER = "Inbox"
DEFAULT_SITE_ID = "lab.test,33333333-3333-3333-3333-333333333333,44444444-4444-4444-4444-444444444444"
DEFAULT_CHANNEL_DIR = "cskf-lab-channel"
DEFAULT_LAST_TS = "2026-01-01T00:00:00Z"
DEFAULT_STATE_FILE = "./state/graph-channel-state.json"
DEFAULT_LOCAL_PORT = 8080
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_POLL_INTERVAL = 30


class CardError(Exception):
    """带 D02 退出码（0–4）与错误短码的控制流异常；message 只写可安全展示的原因。"""

    def __init__(self, code: int, short: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.short = short
        self.message = message


class SecretBox:
    """线程安全的敏感值集合：登记后日志与错误文本中的明文替换为 ***。"""

    def __init__(self) -> None:
        # 锁保护并发 mock 线程与主线程；只登记长度 ≥4 的值，避免误替换短词。
        self._lock = threading.Lock()
        self._items: set[str] = set()

    def add(self, value: Optional[str]) -> None:
        """登记令牌/断言/secret；空白或过短值忽略。"""
        if value and len(value) >= 4:
            with self._lock:
                self._items.add(value)

    def scrub(self, text: str) -> str:
        """按长度降序把所有已登记敏感值替换为 ***，长值优先防止部分遮盖。"""
        with self._lock:
            items = sorted(self._items, key=len, reverse=True)
        for item in items:
            if item in text:
                text = text.replace(item, "***")
        return text

    def reset(self) -> None:
        """清空集合；仅在 selftest 与进程初始化时调用，防止测试值残留。"""
        with self._lock:
            self._items.clear()


@dataclass
class HttpResponse:
    """传输层统一响应：status 为 HTTP 状态码，body 为原始字节，headers 键一律小写。"""

    status: int
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)
```

条件：见卡头前提；本段仅声明常量、异常与内存集合，Python 3.11+；不导入 `cryptography`、`requests` 或 `msal`。
检测/噪声：无独立行为，随主流程触发；只有静态声明，不产生文件、网络或进程事件。

### 2. 日志、严格 JSON 解析与 URL/时间辅助

本段实现 D02 JSON Lines 日志与 `SECRETS` 脱敏、严格 JSON 解析（拒绝 BOM、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB）、RFC 3339 时间规范化、去查询串 URL、`Retry-After` 解析与 base64url 编解码。

以下为 `graph_mail_onedrive_poll.py` 第 2/16 段。

```python
# graph_mail_onedrive_poll.py 第 2/16 段：日志、严格 JSON 解析与 URL/时间辅助

LOG_THRESHOLD = LEVEL_NUM[DEFAULT_LOG_LEVEL]  # 当前日志阈值，main 按 --log-level 更新
SECRETS = SecretBox()                         # 全局脱敏集合，各组件通过 add 登记敏感值


def utc_now() -> str:
    """生成 RFC 3339 UTC 毫秒时间戳（带 Z），供日志与结果记录使用。"""
    # timezone.utc 避免本地时区；timespec 毫秒与 D02 示例一致。
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def emit_log(level: str, event: str, rc: int, msg: str, *, err: Optional[str] = None,
             byte_count: Optional[int] = None, duration_ms: Optional[int] = None,
             task_id: str = "", stream: Optional[io.TextIOBase] = None) -> None:
    """按 D02 第 4 节向 stderr（或 stream）写 JSON Lines；低于阈值丢弃；失败不影响退出码。"""
    if LEVEL_NUM.get(level, 1) < LOG_THRESHOLD:
        return
    # msg/err 先脱敏再压单行并限长 256 字符，防止令牌或换行破坏日志结构。
    clean_msg = SECRETS.scrub(str(msg)).replace("\r", " ").replace("\n", " ")[:256]
    entry: dict[str, Any] = {
        "ts": utc_now(), "level": level, "component": COMPONENT, "event": event,
        "session_id": "", "task_id": task_id, "rc": rc, "msg": clean_msg,
    }
    if err is not None:
        entry["err"] = SECRETS.scrub(str(err)).replace("\r", " ").replace("\n", " ")[:256]
    # 可选数值字段只在有值时出现，不写 null 占位。
    if byte_count is not None:
        entry["bytes"] = int(byte_count)
    if duration_ms is not None:
        entry["duration_ms"] = int(duration_ms)
    out = stream if stream is not None else sys.stderr
    out.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
    out.flush()


def parse_json_config_bytes(raw: bytes) -> dict[str, Any]:
    """严格解析 UTF-8 JSON 对象：拒绝超 1 MiB、BOM、非 UTF-8、重复键、NaN/Infinity 与顶层非对象。"""
    if len(raw) > MAX_CONFIG_BYTES:
        raise CardError(3, "E_JSON", "JSON input exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(3, "E_JSON", "UTF-8 BOM is not allowed")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(3, "E_JSON", f"JSON is not valid UTF-8: {exc}") from exc

    def reject_constant(token: str) -> Any:
        # Python json 默认接受 NaN/Infinity，本卡按非法 JSON 拒绝。
        raise ValueError(f"non-standard constant {token}")

    def no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        # 每层对象构造前检查重名键，避免后值静默覆盖前值。
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate key: {key}")
            result[key] = value
        return result

    try:
        obj = json.loads(text, object_pairs_hook=no_duplicate_keys, parse_constant=reject_constant)
    except ValueError as exc:
        raise CardError(3, "E_JSON", f"invalid JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise CardError(3, "E_JSON", "JSON top-level value must be an object")
    return obj


def parse_rfc3339_utc(value: str) -> str:
    """校验并规范化 RFC 3339 时间戳为 UTC `YYYY-MM-DDTHH:MM:SSZ`；无时区或语法错抛 E_ARG。"""
    if not isinstance(value, str) or not value.strip():
        raise CardError(1, "E_ARG", "last_ts must be non-empty RFC 3339 string")
    text = value.strip()
    # 统一尾部 Z 为 +00:00 后要求显式时区，再转 UTC。
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise CardError(1, "E_ARG", "last_ts is not an RFC 3339 timestamp") from exc
    if parsed.tzinfo is None:
        raise CardError(1, "E_ARG", "last_ts must include timezone (Z or offset)")
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def strip_query(url: str) -> str:
    """返回去掉 userinfo、查询串与片段的 URL，用于日志与错误文本，避免泄露 delta/upload 令牌。"""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    # IPv6 主机在 netloc 中需要方括号。
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    netloc = host + (f":{parts.port}" if parts.port else "")
    return f"{parts.scheme}://{netloc}{parts.path}"


def parse_retry_after(headers: Mapping[str, str], default: float = 2.0) -> float:
    """解析 429 的 Retry-After（秒数或 HTTP-date），限制在 0–3600 秒；缺失返回 default。"""
    raw = headers.get("retry-after")
    if raw is None or not str(raw).strip():
        return default
    value: Optional[float] = None
    try:
        # 优先按非负秒数解析（Graph 常见），浮点也兼容。
        value = float(str(raw).strip())
    except ValueError:
        # HTTP-date 与当前 UTC 求差；不可解析时回退 default。
        try:
            dt = email.utils.parsedate_to_datetime(str(raw).strip())
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            value = (dt - datetime.now(timezone.utc)).total_seconds()
        except (TypeError, ValueError):
            value = default
    return max(0.0, min(float(default if value is None else value), MAX_RETRY_AFTER_SEC))


def b64url_encode(raw: bytes) -> str:
    """base64url 无填充编码（RFC 4648 §5），用于 JWT 段与 x5t。"""
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    """base64url 无填充解码（补回 padding）；非法编码抛 ValueError 由调用方归 E_VERIFY。"""
    return base64.urlsafe_b64decode((text + "=" * (-len(text) % 4)).encode("ascii"))
```

条件：见卡头前提；`parse_json_config_bytes` 供配置与状态文件使用；`emit_log` 写 `stderr` 失败不影响退出码。
检测/噪声：无独立行为，随配置读取、令牌/Graph 调用与任务处理触发；日志为本程序自产记录，重定向文件由调用方 shell 创建。

### 3. 命令行解析与路径/URL 校验

本段实现 `usage`、`parse_args`、`_validate_path_value` 与 `validate_base_url`：模式三选一，占位符可通过 D02 命令行选项覆盖，secret 类参数被拒绝；路径拒绝超长/NUL/`..`，URL 拒绝非回环明文 http、userinfo、查询串与片段，并去掉末尾斜杠。

以下为 `graph_mail_onedrive_poll.py` 第 3/16 段。

```python
# graph_mail_onedrive_poll.py 第 3/16 段：命令行解析与路径/URL 校验

CLI_VALUE_FLAGS = {
    "--config": "config", "--log-level": "log_level", "--max-polls": "max_polls",
    "--poll-interval": "poll_interval", "--entra-token-base": "entra_token_base",
    "--graph-base": "graph_base", "--tenant-id": "tenant_id", "--client-id": "client_id",
    "--cert-thumbprint": "cert_thumbprint", "--mailbox": "mailbox", "--folder": "folder",
    "--site-id": "site_id", "--channel-dir": "channel_dir", "--last-ts": "last_ts",
    "--state-file": "state_file", "--local-port": "local_port",
}


def usage() -> None:
    """向 stdout 打印用法与四层配置说明，不读配置、不联网。"""
    print("Microsoft Graph mail/OneDrive poll channel (R-C2X-115, lab only)\n"
          "  one of --run | --mock | --selftest\n"
          "  --config <file> --log-level <L> --max-polls <N> --poll-interval <SEC> --local-port <P>\n"
          "  --allow-client-secret --help (other placeholder flags: see card table)\n"
          "  secrets: CSKF_CERT_KEY_FILE or CSKF_CLIENT_SECRET (only with flag)")


def parse_args(argv: list[str]) -> dict[str, Any]:
    """解析选项；未知参数、缺值、未选/多选模式、secret 放命令行均抛 E_ARG(1)。"""
    opts: dict[str, Any] = {"mode": None, "allow_client_secret": False}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--help":
            return {"help": True}
        if arg in ("--run", "--mock", "--selftest"):
            # 模式只能三选一，重复给出直接拒绝，避免启动歧义。
            if opts["mode"] is not None:
                raise CardError(1, "E_ARG", "only one of --run/--mock/--selftest may be given")
            opts["mode"] = arg[2:]
            i += 1
            continue
        if arg == "--allow-client-secret":
            opts["allow_client_secret"] = True
            i += 1
            continue
        if arg.startswith("--"):
            if arg in ("--client-secret", "--cert-key-file", "--password", "--cert-assertion"):
                # secret 放命令行会进入进程列表与安全日志，要求改用 CSKF_* 环境变量。
                raise CardError(1, "E_ARG", f"{arg} is not accepted; use CSKF_* environment variables")
            key = CLI_VALUE_FLAGS.get(arg)
            if key is None:
                raise CardError(1, "E_ARG", f"unknown argument: {arg}")
            if i + 1 >= len(argv):
                raise CardError(1, "E_ARG", f"{arg} requires a value")
            opts[key] = argv[i + 1]
            i += 2
            continue
        raise CardError(1, "E_ARG", f"unknown argument: {arg}")
    if opts["mode"] not in ("run", "mock", "selftest"):
        raise CardError(1, "E_ARG", "one of --run/--mock/--selftest is required")
    return opts


def _validate_path_value(value: str, name: str) -> str:
    """校验 path 字段：1–260 字符、无 NUL、无 `..` 段；不要求路径已存在。"""
    if not isinstance(value, str) or not value or len(value) > STATE_PATH_MAX or "\x00" in value:
        raise CardError(1, "E_ARG", f"{name} must be 1..260 chars without NUL")
    # 同时按 / 与反斜杠切分，防止 Windows 风格 ..\\ 绕过。
    if any(seg == ".." for seg in value.replace("\\", "/").split("/")):
        raise CardError(1, "E_ARG", f"{name} must not contain '..' path segment")
    return value


def validate_base_url(value: str, name: str, *, allow_path: bool) -> str:
    """校验 URL 基址：仅 http/https、无 userinfo/查询/片段，明文 http 只限回环，去掉末尾斜杠。"""
    if not isinstance(value, str) or not value or len(value) > 512 or any(c.isspace() for c in value):
        raise CardError(1, "E_ARG", f"{name} must be a URL without whitespace")
    parts = urllib.parse.urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CardError(1, "E_ARG", f"{name} must be an absolute http(s) URL")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise CardError(1, "E_ARG", f"{name} must not contain userinfo, query or fragment")
    # 明文 http 只允许回环 mock；测试租户必须显式 https，不提供降级开关。
    if parts.scheme == "http" and parts.hostname.lower() not in LOOPBACK_HOSTS:
        raise CardError(1, "E_ARG", f"{name}: plain http is allowed for loopback only")
    raw_path = parts.path.rstrip("/")
    if not allow_path and raw_path:
        raise CardError(1, "E_ARG", f"{name} must not contain a path")
    if allow_path and raw_path:
        if not re.fullmatch(r"/[A-Za-z0-9._~/-]+", raw_path) or ".." in raw_path.split("/"):
            raise CardError(1, "E_ARG", f"{name} path contains unsupported characters or '..'")
    # 重组时去掉末尾斜杠，便于安全拼接 /users、/sites。
    return f"{parts.scheme}://{parts.netloc}{raw_path}"
```

条件：见卡头前提；`--selftest` 与 `--help` 不读配置文件；`parse_args` 不接触网络与磁盘。
检测/噪声：参数解析只读 argv，不产生网络或文件事件；非法参数抛 `CardError(1,"E_ARG")` 由 `main` 记 `fatal`。

### 4. 四层配置合并与校验

本段定义 `Config`、`_pick_str`、`_pick_int`、`load_config_file` 与 `build_config`，按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」合并并校验所有占位符格式；`run` 模式要求存在证书私钥路径，或显式 `--allow-client-secret` 且提供 secret。

以下为 `graph_mail_onedrive_poll.py` 第 4/16 段。

```python
# graph_mail_onedrive_poll.py 第 4/16 段：四层配置合并与校验

KNOWN_JSON_FIELDS = {
    "entra_token_base", "graph_base", "tenant_id", "client_id", "cert_thumbprint",
    "mailbox", "folder", "site_id", "channel_dir", "last_ts", "state_file",
    "local_port", "log_level", "poll_interval", "max_polls",
}


@dataclass
class Config:
    """合并校验后的运行配置；secret 字段只从环境变量填充，不写回 JSON 或日志。"""

    mode: str
    entra_token_base: str
    graph_base: str
    tenant_id: str
    client_id: str
    cert_thumbprint: str
    mailbox: str
    folder: str
    site_id: str
    channel_dir: str
    last_ts: str
    state_file: str
    local_port: int
    log_level: str
    max_polls: int
    poll_interval: int
    cert_key_file: str = ""
    client_secret: str = ""
    allow_client_secret: bool = False


def _pick_str(cli: Mapping[str, Any], cli_key: str, json_cfg: Mapping[str, Any], json_key: str,
              env: Mapping[str, str], env_key: str, default: str) -> str:
    """按 CLI > env > JSON > default 取字符串；JSON 非字符串抛 E_VERIFY，空串抛 E_ARG。"""
    if cli.get(cli_key) is not None:
        return str(cli[cli_key])
    env_value = env.get(env_key)
    if env_value is not None and env_value != "":
        return env_value
    if json_key in json_cfg:
        value = json_cfg[json_key]
        if not isinstance(value, str):
            raise CardError(3, "E_VERIFY", f"{json_key} must be a string")
        if value == "":
            raise CardError(1, "E_ARG", f"{json_key} must not be empty")
        return value
    return default


def _pick_int(cli: Mapping[str, Any], cli_key: str, json_cfg: Mapping[str, Any], json_key: str,
              env: Mapping[str, str], env_key: str, default: int, lo: int, hi: int) -> int:
    """按 CLI/env/JSON/default 取十进制整数；CLI 语法错 E_ARG，env/JSON 类型错 E_VERIFY，越界 E_ARG。"""
    if cli.get(cli_key) is not None:
        try:
            value = int(str(cli[cli_key]), 10)
        except ValueError as exc:
            raise CardError(1, "E_ARG", f"{cli_key} must be decimal integer") from exc
        if not lo <= value <= hi:
            raise CardError(1, "E_ARG", f"{cli_key} out of range {lo}..{hi}")
        return value
    env_value = env.get(env_key)
    if env_value is not None and env_value != "":
        try:
            value = int(env_value, 10)
        except ValueError as exc:
            raise CardError(3, "E_VERIFY", f"{env_key} is not decimal integer") from exc
        if not lo <= value <= hi:
            raise CardError(1, "E_ARG", f"{env_key} out of range {lo}..{hi}")
        return value
    if json_key in json_cfg:
        value = json_cfg[json_key]
        # bool 是 int 子类，必须显式拒绝，避免 true/false 当作 1/0。
        if isinstance(value, bool) or not isinstance(value, int):
            raise CardError(3, "E_VERIFY", f"{json_key} must be an integer")
        if not lo <= value <= hi:
            raise CardError(1, "E_ARG", f"{json_key} out of range {lo}..{hi}")
        return value
    return default


def load_config_file(cli: Mapping[str, Any], env: Mapping[str, str]) -> dict[str, Any]:
    """按 CLI --config > CSKF_CONFIG > ./cskf.json 读配置；显式指定但不存在退出 1，默认缺失跳过。"""
    cli_path = cli.get("config")
    env_path = env.get("CSKF_CONFIG", "").strip()
    explicit = bool(cli_path or env_path)
    path = Path(str(cli_path if cli_path else (env_path if env_path else "./cskf.json")))
    if not path.exists():
        if explicit:
            raise CardError(1, "E_ARG", "explicit config not found")
        return {}
    try:
        raw = path.read_bytes()
    except PermissionError as exc:
        raise CardError(4, "E_PERM", "config file read denied") from exc
    except OSError as exc:
        raise CardError(1, "E_ARG", f"config file read failed: {type(exc).__name__}") from exc
    return parse_json_config_bytes(raw)


def build_config(cli: Mapping[str, Any], json_cfg: Mapping[str, Any], env: Mapping[str, str]) -> Config:
    """合并四层取值并校验格式；run 模式必须可构造证书签名器或显式允许 client secret。"""
    mode = cli.get("mode")
    if mode not in ("run", "mock", "selftest"):
        raise CardError(1, "E_ARG", "invalid mode")
    # 基址与标识类字段先取再按正则/格式校验，全部失败归 E_ARG(1)。
    token_base = validate_base_url(_pick_str(cli, "entra_token_base", json_cfg, "entra_token_base",
                                             env, "CSKF_ENTRA_TOKEN_BASE", DEFAULT_ENTRA_TOKEN_BASE),
                                   "entra_token_base", allow_path=False)
    graph_base = validate_base_url(_pick_str(cli, "graph_base", json_cfg, "graph_base",
                                             env, "CSKF_GRAPH_BASE", DEFAULT_GRAPH_BASE),
                                   "graph_base", allow_path=True)
    tenant_id = _pick_str(cli, "tenant_id", json_cfg, "tenant_id", env, "CSKF_TENANT_ID", DEFAULT_TENANT_ID)
    client_id = _pick_str(cli, "client_id", json_cfg, "client_id", env, "CSKF_CLIENT_ID", DEFAULT_CLIENT_ID)
    thumbprint = _pick_str(cli, "cert_thumbprint", json_cfg, "cert_thumbprint",
                           env, "CSKF_CERT_THUMBPRINT", DEFAULT_CERT_THUMBPRINT)
    mailbox = _pick_str(cli, "mailbox", json_cfg, "mailbox", env, "CSKF_MAILBOX", DEFAULT_MAILBOX)
    folder = _pick_str(cli, "folder", json_cfg, "folder", env, "CSKF_FOLDER", DEFAULT_FOLDER)
    site_id = _pick_str(cli, "site_id", json_cfg, "site_id", env, "CSKF_SITE_ID", DEFAULT_SITE_ID)
    channel_dir = _pick_str(cli, "channel_dir", json_cfg, "channel_dir", env, "CSKF_CHANNEL_DIR", DEFAULT_CHANNEL_DIR)
    last_ts_raw = _pick_str(cli, "last_ts", json_cfg, "last_ts", env, "CSKF_LAST_TS", DEFAULT_LAST_TS)
    state_file = _pick_str(cli, "state_file", json_cfg, "state_file", env, "CSKF_STATE_FILE", DEFAULT_STATE_FILE)
    log_level = _pick_str(cli, "log_level", json_cfg, "log_level", env, "CSKF_LOG_LEVEL", DEFAULT_LOG_LEVEL)
    if not GUID_RE.fullmatch(tenant_id) or not GUID_RE.fullmatch(client_id):
        raise CardError(1, "E_ARG", "tenant_id/client_id must be GUID")
    if not THUMBPRINT_RE.fullmatch(thumbprint):
        raise CardError(1, "E_ARG", "cert_thumbprint must be 40 hex characters")
    if not MAILBOX_RE.fullmatch(mailbox):
        raise CardError(1, "E_ARG", "mailbox must be a valid SMTP address")
    if not FOLDER_RE.fullmatch(folder):
        raise CardError(1, "E_ARG", "folder contains unsupported characters")
    if not SITE_ID_RE.fullmatch(site_id):
        raise CardError(1, "E_ARG", "site_id contains unsupported characters")
    # channel_dir 额外拒绝首尾 /、//、空段与 ..；state_file 按 D02 path 约束校验。
    if (not CHANNEL_DIR_RE.fullmatch(channel_dir) or channel_dir.startswith("/") or channel_dir.endswith("/")
            or "//" in channel_dir or ".." in channel_dir.split("/")):
        raise CardError(1, "E_ARG", "channel_dir must be a relative path without '..' or empty segments")
    last_ts = parse_rfc3339_utc(last_ts_raw)
    state_file = _validate_path_value(state_file, "state_file")
    local_port = _pick_int(cli, "local_port", json_cfg, "local_port", env, "CSKF_LOCAL_PORT",
                           DEFAULT_LOCAL_PORT, 1, 65535)
    max_polls = _pick_int(cli, "max_polls", json_cfg, "max_polls", env, "CSKF_MAX_POLLS", 0, 0, 1000000)
    poll_interval = _pick_int(cli, "poll_interval", json_cfg, "poll_interval", env, "CSKF_POLL_INTERVAL",
                              DEFAULT_POLL_INTERVAL, 1, 86400)
    if log_level not in LEVEL_NUM:
        raise CardError(1, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR")
    # secret 只从环境变量读取：证书私钥路径优先，client_secret 只在显式允许时可用。
    cert_key_file = env.get("CSKF_CERT_KEY_FILE", "").strip()
    client_secret = env.get("CSKF_CLIENT_SECRET", "").strip()
    if client_secret:
        SECRETS.add(client_secret)
    allow_secret = bool(cli.get("allow_client_secret")) or \
        env.get("CSKF_ALLOW_CLIENT_SECRET", "").strip().lower() in ("1", "true", "yes")
    if mode == "run" and not cert_key_file and not (allow_secret and client_secret):
        raise CardError(1, "E_ARG", "run needs CSKF_CERT_KEY_FILE or --allow-client-secret + CSKF_CLIENT_SECRET")
    return Config(mode=mode, entra_token_base=token_base, graph_base=graph_base, tenant_id=tenant_id,
                  client_id=client_id, cert_thumbprint=thumbprint.upper(), mailbox=mailbox, folder=folder,
                  site_id=site_id, channel_dir=channel_dir, last_ts=last_ts, state_file=state_file,
                  local_port=local_port, log_level=log_level, max_polls=max_polls,
                  poll_interval=poll_interval, cert_key_file=cert_key_file,
                  client_secret=client_secret, allow_client_secret=allow_secret)
```

条件：见卡头前提；`--selftest` 不调用 `load_config_file`；`build_config` 读取 `CSKF_CERT_KEY_FILE`/`CSKF_CLIENT_SECRET`，`--mock` 的电文参数会由 `prepare_mock_config` 再强制为回环。
检测/噪声：配置解析只读 argv、环境变量与本地 JSON，不联网；`run` 缺证书且未显式允许 secret 时在联网前退出 1。

### 5. 持久化状态文件

本段实现 `StateStore`：保存 `mail.delta_link`、`mail.last_ts`、`mail.processed`、`onedrive.etags` 与 `onedrive.processed`，每通道最多 512 个已处理 ID；加载损坏/超 1 MiB 退出 3，保存走临时文件 + `fsync` + `os.replace` 原子替换，POSIX 置 0600。

以下为 `graph_mail_onedrive_poll.py` 第 5/16 段。

```python
# graph_mail_onedrive_poll.py 第 5/16 段：持久化状态文件


def default_state(last_ts: str) -> dict[str, Any]:
    """构造空状态：schema=1，邮件与 OneDrive 各留 delta_link/etags 与 processed 列表。"""
    return {"schema": 1, "mail": {"delta_link": "", "last_ts": last_ts, "processed": []},
            "onedrive": {"etags": {}, "processed": []}}


def validate_state_obj(obj: Any) -> dict[str, Any]:
    """校验状态结构；任何字段类型不符抛 E_VERIFY(3)，不静默清零。"""
    if not isinstance(obj, dict) or obj.get("schema") != 1:
        raise CardError(3, "E_VERIFY", "state schema must be 1")
    mail, drive = obj.get("mail"), obj.get("onedrive")
    if not isinstance(mail, dict) or not isinstance(drive, dict):
        raise CardError(3, "E_VERIFY", "state must contain mail and onedrive objects")
    if not isinstance(mail.get("delta_link"), str) or not isinstance(mail.get("last_ts"), str):
        raise CardError(3, "E_VERIFY", "state mail.delta_link/last_ts must be strings")
    if not isinstance(mail.get("processed"), list) or not all(isinstance(x, str) for x in mail["processed"]):
        raise CardError(3, "E_VERIFY", "state mail.processed must be string list")
    etags = drive.get("etags")
    if not isinstance(etags, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in etags.items()):
        raise CardError(3, "E_VERIFY", "state onedrive.etags must be string map")
    if not isinstance(drive.get("processed"), list) or not all(isinstance(x, str) for x in drive["processed"]):
        raise CardError(3, "E_VERIFY", "state onedrive.processed must be string list")
    return obj


@dataclass
class StateStore:
    """状态存储；path=None 为纯内存态（--mock/自检），否则读写磁盘 JSON。"""

    path: Optional[str]
    data: dict[str, Any] = field(default_factory=lambda: default_state(DEFAULT_LAST_TS))
    loaded: bool = False

    def load(self, last_ts: str) -> None:
        """加载状态文件；不存在用默认状态；存在但损坏/超 1 MiB 分别抛 E_JSON/E_VERIFY。"""
        self.data = default_state(last_ts)
        if not self.path:
            self.loaded = True
            return
        target = Path(self.path)
        if not target.exists():
            self.loaded = True
            return
        try:
            raw = target.read_bytes()
        except PermissionError as exc:
            raise CardError(4, "E_PERM", "state file read denied") from exc
        except OSError as exc:
            raise CardError(3, "E_VERIFY", f"state file read failed: {type(exc).__name__}") from exc
        if len(raw) > MAX_CONFIG_BYTES:
            raise CardError(3, "E_JSON", "state file exceeds 1 MiB")
        try:
            obj = parse_json_config_bytes(raw)
        except CardError as exc:
            raise CardError(3, "E_JSON", f"state file JSON invalid: {exc.short}") from exc
        self.data = validate_state_obj(obj)
        # 旧状态缺 last_ts 时补当前配置值；已有 delta_link 时优先使用 delta_link。
        if not self.data["mail"].get("last_ts"):
            self.data["mail"]["last_ts"] = last_ts
        self.loaded = True

    def save(self) -> None:
        """原子保存到磁盘；内存态直接返回；权限拒绝 E_PERM(4)，其他 I/O 失败 E_INTERNAL(2)。"""
        if not self.path:
            return
        target = Path(self.path)
        tmp_name = ""
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(self.data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
            # 同目录临时文件保证 os.replace 原子；fsync 后再替换，降低断电丢状态概率。
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=str(target.parent),
                                             prefix=".graph-state-", suffix=".tmp", delete=False) as handle:
                tmp_name = handle.name
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, target)
            tmp_name = ""
            if os.name == "posix":
                os.chmod(target, 0o600)
        except PermissionError as exc:
            raise CardError(4, "E_PERM", "state file write denied") from exc
        except OSError as exc:
            raise CardError(2, "E_INTERNAL", f"state file write failed: {type(exc).__name__}") from exc
        finally:
            # 替换失败时清理残留临时文件。
            if tmp_name:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass

    def is_processed(self, branch: str, tid: str) -> bool:
        """查询分支 processed 是否已含该 task_id，用于 delta 重放与 eTag 变化去重。"""
        return tid in self.data[branch]["processed"]

    def mark_processed(self, branch: str, tid: str) -> None:
        """记录已处理 task_id；重复不追加，超过 512 条按插入顺序丢弃最旧项。"""
        items = self.data[branch]["processed"]
        if tid not in items:
            items.append(tid)
            if len(items) > MAX_PROCESSED_IDS:
                del items[: len(items) - MAX_PROCESSED_IDS]
```

条件：见卡头前提；`--run` 使用 `<STATE_FILE>` 磁盘路径，`--mock`/自检使用内存态；损坏状态由操作者检查后处理，程序不自动清零。
检测/噪声：磁盘状态保存产生临时文件创建、改名与目标写入；`--mock` 不落盘，仅内存字典变化。

### 6. 标准库 HTTP 传输

本段实现 `NoRedirect` 与 `UrllibTransport`：封装 `urllib.request`，禁用自动重定向，默认系统 CA 校验证书；非 2xx 以 `HttpResponse` 返回，`URLError`/超时/TLS 失败分别归 `E_NET`、`E_TIMEOUT`、`E_VERIFY`，错误文本只含去查询串 URL。

以下为 `graph_mail_onedrive_poll.py` 第 6/16 段。

```python
# graph_mail_onedrive_poll.py 第 6/16 段：标准库 HTTP 传输


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """禁用 urllib 自动跟随 3xx，避免 Authorization 或带令牌查询串被转发到未知主机。"""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any,
                         newurl: str) -> Optional[urllib.request.Request]:
        # 返回 None 让上层收到 HTTPError(3xx)，由调用方显式决定是否安全跟随。
        return None


@dataclass
class UrllibTransport:
    """基于 urllib.request 的最小传输层，接口与自检 ScriptedTransport 一致。"""

    timeout: float = 30.0

    def __post_init__(self) -> None:
        # 默认系统信任库与证书校验开启；HTTPS 与回环 HTTP 共用同一 opener，禁用自动重定向。
        context = ssl.create_default_context()
        self._opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPSHandler(context=context))

    def request(self, method: str, url: str, *, headers: Optional[dict[str, str]] = None,
                body: Optional[bytes] = None, timeout: Optional[float] = None) -> HttpResponse:
        """发送一次 HTTP 请求；2xx/3xx/4xx/5xx 返回 HttpResponse，网络与 TLS 异常按 D02 抛出。"""
        wait = self.timeout if timeout is None else timeout
        try:
            request = urllib.request.Request(url, data=body, headers=dict(headers or {}), method=method)
        except ValueError as exc:
            # URL/头含非法字符属本地构造错误，不发起连接。
            raise CardError(3, "E_VERIFY", f"invalid request: {type(exc).__name__}") from exc
        try:
            with self._opener.open(request, timeout=wait) as resp:
                return HttpResponse(int(resp.status), resp.read(), {k.lower(): v for k, v in resp.headers.items()})
        except urllib.error.HTTPError as exc:
            # HTTPError 也是文件对象；读尽响应体释放连接，返回状态码与响应头。
            raw = exc.read() if exc.fp else b""
            hdrs = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
            return HttpResponse(int(exc.code), raw, hdrs)
        except urllib.error.URLError as exc:
            reason = exc.reason
            safe_url = strip_query(url)
            # SSLError 为证书链/主机名校验失败，按 D02 归 E_VERIFY(3)。
            if isinstance(reason, ssl.SSLError):
                raise CardError(3, "E_VERIFY", f"TLS verification failed: {safe_url}") from exc
            # 超时归 E_TIMEOUT(2)，其余 DNS/连接拒绝/重置归 E_NET(2)。
            if isinstance(reason, (TimeoutError, socket.timeout)) or "timed out" in str(reason).lower():
                raise CardError(2, "E_TIMEOUT", f"request timed out: {safe_url}") from exc
            raise CardError(2, "E_NET", f"network error: {type(reason).__name__}") from exc
        except (TimeoutError, socket.timeout) as exc:
            # 少数平台读响应体阶段直接抛 timeout，未包进 URLError，单独兜底。
            raise CardError(2, "E_TIMEOUT", f"request timed out: {strip_query(url)}") from exc
```

条件：见卡头前提；`--run` 使用系统信任库校验 HTTPS，回环 mock 使用明文 `http://127.0.0.1:<LOCAL_PORT>`；不提供 `verify=False`。
检测/噪声：每次请求产生一条出站 TCP 连接，`http.request` 日志为 DEBUG 且只含方法与去查询串路径；主机/出口可见连接周期与 TLS SNI（真实测试租户域由测试方配置）。

### 7. 证书断言 JWT 与令牌提供者

本段实现证书断言构造与签名（`build_assertion_jwt`、`load_cert_signer`、`lab_mock_signer`）以及 `TokenProvider`：证书断言优先，缓存 `access_token` 并在到期前 60 秒刷新；令牌端点 401 归 `E_AUTH`（4）、403 归 `E_PERM`（4）、429 读 `Retry-After` 重试一次后归 `E_RATE_LIMIT`（2），其他错误不打印响应体。

以下为 `graph_mail_onedrive_poll.py` 第 7/16 段。

```python
# graph_mail_onedrive_poll.py 第 7/16 段：证书断言 JWT 与令牌提供者


def load_cert_signer(key_path: str) -> Callable[[bytes], bytes]:
    """读取测试私钥 PEM 并返回 RS256 签名回调；缺 cryptography/不可读/解析失败按 E_VERIFY 或 E_PERM。"""
    try:
        # 延迟导入：只有 --run 证书路径需要，--selftest/--mock 在纯标准库环境可运行。
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
    except ImportError as exc:
        raise CardError(3, "E_VERIFY", "cryptography>=42 is required for certificate assertion") from exc
    try:
        pem = Path(key_path).read_bytes()
    except PermissionError as exc:
        raise CardError(4, "E_PERM", "CSKF_CERT_KEY_FILE is not readable") from exc
    except OSError as exc:
        raise CardError(3, "E_VERIFY", f"CSKF_CERT_KEY_FILE unreadable: {type(exc).__name__}") from exc
    try:
        private_key = serialization.load_pem_private_key(pem, password=None)
    except Exception as exc:
        # 私钥格式/口令错误只暴露异常类型，不打印密钥或异常消息。
        raise CardError(3, "E_VERIFY", f"private key parse failed: {type(exc).__name__}") from exc

    def sign(data: bytes) -> bytes:
        # Entra client_assertion 要求 RS256（RSASSA-PKCS1-v1_5 + SHA-256）。
        return private_key.sign(data, padding.PKCS1v15(), hashes.SHA256())

    return sign


def lab_mock_signer(thumbprint: str) -> Callable[[bytes], bytes]:
    """仅回环 mock 使用：返回非 RSA 占位签名，供本地 /token 校验 JWT 头与载荷结构。"""
    def sign(data: bytes) -> bytes:
        # mock 把签名当作不透明字节；真实租户必须走 load_cert_signer 的 RS256。
        return b"lab-mock:" + hashlib.sha256(data).digest()

    return sign


def build_assertion_jwt(client_id: str, token_url: str, thumbprint: str, now_epoch: float,
                        signer: Callable[[bytes], bytes], lifetime: int = ASSERTION_LIFETIME_SEC) -> str:
    """构造 Entra client assertion JWT：头含 x5t，载荷含 aud/iss/sub/jti/nbf/iat/exp，三段 base64url。"""
    issued = int(now_epoch)
    # x5t 是 SHA-1 指纹 20 字节的 base64url 无填充值，不是 40 位十六进制本身。
    header = {"alg": "RS256", "typ": "JWT", "x5t": b64url_encode(bytes.fromhex(thumbprint))}
    claims = {"aud": token_url, "iss": client_id, "sub": client_id, "jti": uuid.uuid4().hex,
              "nbf": issued - ASSERTION_CLOCK_SKEW_SEC, "iat": issued, "exp": issued + lifetime}
    # 固定紧凑 JSON 与排序键便于自检复现；base64url 去填充符合 RFC 7515 附件 B。
    header_b64 = b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("ascii"))
    claims_b64 = b64url_encode(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode("ascii"))
    signature = signer(f"{header_b64}.{claims_b64}".encode("ascii"))
    if not isinstance(signature, (bytes, bytearray)) or not signature:
        raise CardError(3, "E_VERIFY", "assertion signer returned empty signature")
    return f"{header_b64}.{claims_b64}.{b64url_encode(bytes(signature))}"


class TokenProvider:
    """Entra 令牌提供者：证书断言优先、缓存令牌、401 时强制刷新、令牌端点 429 读 Retry-After 重试一次。"""

    def __init__(self, token_url: str, client_id: str, thumbprint: str, scope: str, transport: Any,
                 *, signer: Optional[Callable[[bytes], bytes]] = None, client_secret: str = "",
                 allow_client_secret: bool = False, clock: Callable[[], float] = time.monotonic,
                 wall_clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> None:
        self.token_url, self.client_id, self.thumbprint, self.scope = token_url, client_id, thumbprint, scope
        self.transport, self.signer, self.client_secret = transport, signer, client_secret
        self.allow_client_secret, self.clock, self.wall_clock, self.sleep = \
            allow_client_secret, clock, wall_clock, sleep
        self._token, self._expires_at = "", 0.0

    def _form_fields(self) -> dict[str, str]:
        """构造令牌表单；有签名器只用 client_assertion，否则仅在显式允许时使用 client_secret。"""
        fields = {"client_id": self.client_id, "scope": self.scope, "grant_type": "client_credentials"}
        if self.signer is not None:
            assertion = build_assertion_jwt(self.client_id, self.token_url, self.thumbprint,
                                            self.wall_clock(), self.signer)
            # 断言等同临时凭据，登记脱敏集合防止错误消息意外带出。
            SECRETS.add(assertion)
            fields["client_assertion_type"] = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
            fields["client_assertion"] = assertion
            return fields
        if self.allow_client_secret and self.client_secret:
            SECRETS.add(self.client_secret)
            fields["client_secret"] = self.client_secret
            return fields
        raise CardError(1, "E_ARG", "no certificate signer or explicitly allowed client secret")

    def get_token(self, force_refresh: bool = False) -> str:
        """返回缓存令牌；缺失、临近过期或 force_refresh 时刷新。"""
        # 提前 60 秒刷新，避免令牌在 Graph 请求途中过期造成无谓 401。
        if not force_refresh and self._token and self.clock() < self._expires_at - TOKEN_REFRESH_SKEW_SEC:
            return self._token
        return self.refresh()

    def refresh(self) -> str:
        """请求令牌端点并校验响应；成功缓存并记 token.issued，错误按 D02 映射退出码。"""
        body = urllib.parse.urlencode(self._form_fields()).encode("ascii")
        headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
        rate_retries = 0
        while True:
            resp = self.transport.request("POST", self.token_url, headers=headers, body=body, timeout=30.0)
            if resp.status == 429 and rate_retries < 1:
                # 令牌端点限流同样读 Retry-After；只重试一次，避免启动阶段长时间阻塞。
                wait = parse_retry_after(resp.headers, 2.0)
                rate_retries += 1
                emit_log("WARN", "token.rate_limited", 2, f"token endpoint 429; sleep {wait:.1f}s",
                         err="E_RATE_LIMIT: retry_after=%.1fs" % wait, duration_ms=int(wait * 1000))
                self.sleep(wait)
                continue
            break
        # 401/403/429/5xx 分支不输出响应体；401 与 OAuth invalid_client 对应 E_AUTH。
        if resp.status == 401:
            raise CardError(4, "E_AUTH", "token endpoint rejected credentials: HTTP 401")
        if resp.status == 403:
            raise CardError(4, "E_PERM", "token endpoint refused application: HTTP 403")
        if resp.status == 429:
            raise CardError(2, "E_RATE_LIMIT", "token endpoint still rate limited after retry")
        if resp.status < 200 or resp.status >= 300:
            raise CardError(2, "E_INTERNAL", f"token endpoint returned HTTP {resp.status}")
        try:
            obj = json.loads(resp.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise CardError(3, "E_VERIFY", "token response is not valid JSON") from exc
        if not isinstance(obj, dict):
            raise CardError(3, "E_VERIFY", "token response must be a JSON object")
        token, expires_in, token_type = obj.get("access_token"), obj.get("expires_in"), obj.get("token_type", "Bearer")
        # access_token 非空字符串、expires_in 正整数、token_type 为 Bearer（大小写不敏感）。
        if not isinstance(token, str) or not token:
            raise CardError(3, "E_VERIFY", "token response missing access_token")
        if isinstance(expires_in, bool) or not isinstance(expires_in, int) or expires_in <= 0:
            raise CardError(3, "E_VERIFY", "token response expires_in must be positive integer")
        if not isinstance(token_type, str) or token_type.lower() != "bearer":
            raise CardError(3, "E_VERIFY", "token response token_type is not Bearer")
        self._token, self._expires_at = token, self.clock() + float(expires_in)
        SECRETS.add(token)
        emit_log("INFO", "token.issued", 0,
                 f"access token cached mode={'cert_assertion' if self.signer is not None else 'client_secret'} "
                 f"expires_in={expires_in}")
        return token
```

条件：见卡头前提；`--run` 证书路径要求 `cryptography` 与只读 PEM 私钥（`CSKF_CERT_KEY_FILE`）；`--mock` 使用 `lab_mock_signer` 与回环端点；`scope` 固定为 `<GRAPH_BASE>/.default`。
检测/噪声：真实测试租户每次令牌刷新在 Entra ID 登录日志留下服务主体 `client_credentials` 登录（认证方式为证书/断言）；mock 只在内存返回固定假令牌，不联网也不产生租户记录。

### 8. Graph 客户端、安全 URL 跟随与分片范围

本段实现 `iter_upload_ranges`、`content_range_header` 与 `GraphClient`：统一附加 Bearer，401 只刷新一次并重放，429 读 `Retry-After` 重试最多 4 次；`deltaLink`/`nextLink` 必须与 `<GRAPH_BASE>` 同源，`/content` 302 与 `uploadUrl` 只允许 HTTPS 或回环且不携带 Authorization；状态映射按 D02 归类。

以下为 `graph_mail_onedrive_poll.py` 第 8/16 段。

```python
# graph_mail_onedrive_poll.py 第 8/16 段：Graph 客户端、安全 URL 跟随与分片范围


def iter_upload_ranges(total: int, chunk_size: int) -> Iterable[tuple[int, int]]:
    """生成上传分片 [start, end]（含端点），end 为最后字节下标；chunk_size 必须为正整数。"""
    if chunk_size <= 0:
        raise CardError(1, "E_ARG", "upload chunk size must be positive")
    start = 0
    while start < total:
        # 最后一片可小于 chunk_size；Graph 允许最后一片不足 320 KiB 整数倍。
        yield start, min(start + chunk_size, total) - 1
        start += chunk_size


def content_range_header(start: int, end: int, total: int) -> str:
    """构造分片上传的 Content-Range 值 `bytes start-end/total`。"""
    return f"bytes {start}-{end}/{total}"


class GraphClient:
    """Graph 请求封装：Bearer 附加、401 一次刷新、429 Retry-After、同源校验与下载/上传安全约束。"""

    def __init__(self, base_url: str, tokens: TokenProvider, transport: Any, *,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.base_url, self.tokens, self.transport, self.sleep = base_url.rstrip("/"), tokens, transport, sleep
        parts = urllib.parse.urlsplit(self.base_url)
        self._scheme, self._netloc = parts.scheme, parts.netloc

    def build_url(self, path: str) -> str:
        """相对路径拼到 graph_base；绝对 URL 先校验同源（deltaLink/nextLink 用）。"""
        if path.startswith(("http://", "https://")):
            parts = urllib.parse.urlsplit(path)
            # 绝对链接必须同 scheme+host，防止状态文件被篡改后把 Bearer 发往外部主机。
            if parts.scheme != self._scheme or parts.netloc != self._netloc or parts.username or parts.password:
                raise CardError(3, "E_VERIFY", "absolute Graph URL must share scheme and host with graph_base")
            return path
        return self.base_url + (path if path.startswith("/") else "/" + path)

    def _error_summary(self, resp: HttpResponse) -> str:
        """提取 Graph 错误体 error.code 作简短诊断，截断并脱敏，不包含正文或令牌。"""
        code = ""
        if 0 < len(resp.body) <= 4096:
            try:
                obj = json.loads(resp.body.decode("utf-8"))
                if isinstance(obj, dict) and isinstance(obj.get("error"), dict):
                    raw_code = obj["error"].get("code", "")
                    code = raw_code[:64] if isinstance(raw_code, str) else ""
            except (UnicodeDecodeError, ValueError):
                code = ""
        return SECRETS.scrub(f"HTTP {resp.status}" + (f" {code}" if code else ""))

    def raise_for_status(self, resp: HttpResponse) -> None:
        """按 D02 映射非 2xx：401 E_AUTH(4)、403 E_PERM(4)、404 E_NOT_FOUND(1)、429 E_RATE_LIMIT(2)、5xx E_INTERNAL(2)。"""
        if 200 <= resp.status < 300:
            return
        summary = self._error_summary(resp)
        mapping = {
            401: (4, "E_AUTH", "Graph rejected token after refresh"),
            403: (4, "E_PERM", "Graph permission/policy denied"),
            404: (1, "E_NOT_FOUND", "Graph resource not found"),
            429: (2, "E_RATE_LIMIT", "Graph still rate limited"),
        }
        if resp.status in mapping:
            code, short, label = mapping[resp.status]
            raise CardError(code, short, f"{label}: {summary}")
        if resp.status >= 500:
            raise CardError(2, "E_INTERNAL", f"Graph server error: {summary}")
        raise CardError(3, "E_VERIFY", f"unexpected Graph response: {summary}")

    def _send_with_retry(self, method: str, url: str, headers: dict[str, str],
                         body: Optional[bytes], *, task_id: str = "") -> HttpResponse:
        """带鉴权发送：401 刷新一次令牌并重放；429 读 Retry-After 休眠后重试最多 4 次。"""
        auth_refreshed, rate_retries = False, 0
        started = time.monotonic()
        while True:
            token = self.tokens.get_token()
            req_headers = dict(headers)
            req_headers["Authorization"] = f"Bearer {token}"
            # DEBUG 日志只记方法与去查询串路径，delta 状态与 upload 预授权参数不入日志。
            emit_log("DEBUG", "http.request", 0, f"{method} {strip_query(url)}")
            resp = self.transport.request(method, url, headers=req_headers, body=body, timeout=120.0)
            duration = int((time.monotonic() - started) * 1000)
            if resp.status == 401 and not auth_refreshed:
                # 401 只允许刷新并重放一次；再次 401 落入 raise_for_status 归 E_AUTH。
                auth_refreshed = True
                emit_log("WARN", "http.auth_refresh", 0,
                         f"HTTP 401 on {method} {strip_query(url)}; refreshing token once",
                         duration_ms=duration, task_id=task_id)
                self.tokens.get_token(force_refresh=True)
                continue
            if resp.status == 429 and rate_retries < MAX_429_RETRIES:
                wait = parse_retry_after(resp.headers, 2.0)
                rate_retries += 1
                emit_log("WARN", "http.rate_limited", 2,
                         f"HTTP 429; sleep Retry-After={wait:.1f}s before retry {rate_retries}/{MAX_429_RETRIES}",
                         err="E_RATE_LIMIT: retry_after=%.1fs" % wait,
                         duration_ms=int(wait * 1000), task_id=task_id)
                self.sleep(wait)
                continue
            return resp

    def request(self, method: str, path: str, *, headers: Optional[dict[str, str]] = None,
                json_body: Optional[dict[str, Any]] = None, raw_body: Optional[bytes] = None,
                task_id: str = "") -> HttpResponse:
        """发送 Graph 请求并返回最终响应；json_body 自动紧凑序列化并设 Content-Type。"""
        if json_body is not None and raw_body is not None:
            raise CardError(1, "E_ARG", "json_body and raw_body are mutually exclusive")
        req_headers, body = dict(headers or {}), raw_body
        if json_body is not None:
            body = json.dumps(json_body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json; charset=utf-8")
        return self._send_with_retry(method, self.build_url(path), req_headers, body, task_id=task_id)

    def request_json(self, method: str, path: str, *, allow_404: bool = False,
                     task_id: str = "", **kwargs: Any) -> tuple[int, Any]:
        """发送请求并在 2xx 解析 JSON；202/204 空体返回 None；非 2xx 按 D02 映射抛错。"""
        resp = self.request(method, path, task_id=task_id, **kwargs)
        if allow_404 and resp.status == 404:
            return 404, None
        self.raise_for_status(resp)
        if not resp.body:
            # 202 Accepted（sendMail）与 204 No Content 无响应体，视为成功。
            return resp.status, None
        try:
            return resp.status, json.loads(resp.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise CardError(3, "E_VERIFY", "Graph response body is not valid JSON") from exc

    def _validate_secondary_url(self, url: str, label: str) -> None:
        """下载重定向与 uploadUrl 的公共约束：绝对 URL、无 userinfo、HTTPS 或回环 HTTP。"""
        parts = urllib.parse.urlsplit(url)
        if not parts.hostname or parts.username or parts.password:
            raise CardError(3, "E_VERIFY", f"{label} must be absolute URL without userinfo")
        if parts.scheme == "https" or (parts.scheme == "http" and parts.hostname.lower() in LOOPBACK_HOSTS):
            return
        raise CardError(3, "E_VERIFY", f"{label} must be HTTPS or loopback HTTP")

    def download_raw(self, path: str, *, task_id: str = "") -> bytes:
        """下载 /content：手动跟随一次 302（不带 Authorization），其他非 2xx 按状态归类。"""
        url = self.build_url(path)
        resp = self._send_with_retry("GET", url, {"Accept": "*/*"}, None, task_id=task_id)
        if resp.status in (301, 302, 303, 307, 308):
            location = resp.headers.get("location", "")
            if not location:
                raise CardError(3, "E_VERIFY", "download redirect missing Location header")
            target = urllib.parse.urljoin(url, location)
            self._validate_secondary_url(target, "download Location")
            # 预签名下载 URL 不需要也不应携带 Authorization，避免凭据外泄。
            second = self.transport.request("GET", target, headers={"Accept": "*/*"}, body=None, timeout=120.0)
            self.raise_for_status(second)
            return second.body
        self.raise_for_status(resp)
        return resp.body

    def put_upload_chunk(self, upload_url: str, chunk: bytes, start: int, end: int, total: int,
                         *, task_id: str = "") -> HttpResponse:
        """向 uploadUrl 发送一片：不带 Authorization，Content-Range 标明范围，429 读 Retry-After 重试。"""
        self._validate_secondary_url(upload_url, "uploadUrl")
        headers = {"Content-Range": content_range_header(start, end, total),
                   "Content-Type": "application/octet-stream", "Accept": "application/json"}
        retries = 0
        while True:
            resp = self.transport.request("PUT", upload_url, headers=headers, body=chunk, timeout=180.0)
            if resp.status == 429 and retries < MAX_429_RETRIES:
                wait = parse_retry_after(resp.headers, 2.0)
                retries += 1
                emit_log("WARN", "http.rate_limited", 2,
                         f"upload chunk HTTP 429; sleep Retry-After={wait:.1f}s before retry {retries}/{MAX_429_RETRIES}",
                         err="E_RATE_LIMIT: retry_after=%.1fs" % wait,
                         duration_ms=int(wait * 1000), task_id=task_id)
                self.sleep(wait)
                continue
            return resp

    def cancel_upload_session(self, upload_url: str, *, task_id: str = "") -> bool:
        """尽力 DELETE uploadUrl 取消未完成会话；失败只返回 False，不覆盖原始错误。"""
        try:
            self._validate_secondary_url(upload_url, "uploadUrl")
            resp = self.transport.request("DELETE", upload_url, headers={}, body=None, timeout=30.0)
        except CardError:
            return False
        if 200 <= resp.status < 300 or resp.status == 404:
            emit_log("INFO", "upload.cancel", 0, "upload session cancelled", task_id=task_id)
            return True
        return False


def build_mail_delta_url(base_url: str, mailbox: str, folder: str, last_ts: str) -> str:
    """首次邮件 delta URL：带 $select 与 $filter=receivedDateTime gt <LAST_TS>，返回绝对 URL。"""
    # 邮箱 @ 保留原样，文件夹与时间做百分号编码防止路径注入；时间冒号保留可读。
    return (f"{base_url}/users/{urllib.parse.quote(mailbox, safe='@.')}"
            f"/mailFolders('{urllib.parse.quote(folder, safe='')}')/messages/delta"
            f"?$select={GRAPH_SELECT_MAIL}&$filter=receivedDateTime%20gt%20{urllib.parse.quote(last_ts, safe=':')}")


def build_drive_root_url(base_url: str, site_id: str, channel_dir: str) -> str:
    """OneDrive 通道根 URL `/sites/<SITE_ID>/drive/root:/<CHANNEL_DIR>`，末尾不带冒号。"""
    return (f"{base_url}/sites/{urllib.parse.quote(site_id, safe=',.-')}"
            f"/drive/root:/{urllib.parse.quote(channel_dir.strip('/'), safe='/')}")
```

条件：见卡头前提；`--run` 的 `deltaLink`/`nextLink` 必须与 `<GRAPH_BASE>` 同源，`/content` 重定向与 `uploadUrl` 只允许 HTTPS 或回环 HTTP；`--mock` 的所有链接均为 `http://127.0.0.1:<LOCAL_PORT>`。
检测/噪声：401 刷新与 429 退避表现为同一请求的重放或间隔后重试；Graph/代理侧可见 Bearer 请求、401/429/5xx 计数；本卡 DEBUG 日志不写查询串。

### 9. 任务解析与安全执行

本段解析邮件 `internetMessageHeaders`（大小写不敏感取 `x-task-id`）、正文 `bodyPreview` 任务 JSON 与 OneDrive `task-<tid>.json`（校验 `tid` 与文件名一致），任务仅支持 `ping` 与限长 `echo`，`execute_task` 生成紧凑结果 JSON，不执行 shell。

以下为 `graph_mail_onedrive_poll.py` 第 9/16 段。

```python
# graph_mail_onedrive_poll.py 第 9/16 段：任务解析与安全执行


def message_header_map(message: Mapping[str, Any]) -> dict[str, str]:
    """把 Graph internetMessageHeaders 数组转成小写名到值的映射；非数组或坏项忽略。"""
    raw = message.get("internetMessageHeaders")
    result: dict[str, str] = {}
    if not isinstance(raw, list):
        return result
    for item in raw:
        if isinstance(item, dict):
            name, value = item.get("name"), item.get("value")
            # 头名大小写不固定，统一小写存储以便查 x-task-id。
            if isinstance(name, str) and isinstance(value, str):
                result[name.strip().lower()] = value.strip()
    return result


def validate_task_object(obj: Any) -> dict[str, Any]:
    """校验任务对象：仅允许 ping 或无参/限长 echo；其他命令按 E_VERIFY 拒绝。"""
    if not isinstance(obj, dict):
        raise CardError(3, "E_VERIFY", "task payload must be a JSON object")
    command = obj.get("command")
    if command == "ping":
        # ping 忽略多余字段，不执行任何动作，返回固定 pong。
        return {"command": "ping", "text": ""}
    if command == "echo":
        text = obj.get("text", "")
        if not isinstance(text, str) or len(text) > MAX_ECHO_CHARS:
            raise CardError(3, "E_VERIFY", "echo text must be string <= 8192 chars")
        return {"command": "echo", "text": text}
    raise CardError(3, "E_VERIFY", "unsupported task command (only ping/echo)")


def parse_task_payload(raw: str) -> dict[str, Any]:
    """解析邮件正文预览中的 JSON 任务；空串/非法 JSON/NaN/Infinity 抛 E_VERIFY。"""
    if not isinstance(raw, str) or not raw.strip():
        raise CardError(3, "E_VERIFY", "task bodyPreview is empty")
    try:
        obj = json.loads(raw, parse_constant=lambda t: (_ for _ in ()).throw(ValueError(t)))
    except ValueError as exc:
        raise CardError(3, "E_VERIFY", f"task payload JSON invalid: {type(exc).__name__}") from exc
    return validate_task_object(obj)


def parse_drive_task(raw: bytes, filename: str) -> tuple[str, dict[str, Any]]:
    """解析 task-<tid>.json：UTF-8 JSON 对象，tid 必须与文件名一致，任务体仅 ping/echo。"""
    match = TASK_FILE_RE.match(filename)
    if not match or len(raw) == 0 or len(raw) > MAX_CONFIG_BYTES:
        raise CardError(3, "E_VERIFY", "drive task filename or size invalid")
    filename_tid = match.group(1)
    try:
        obj = json.loads(raw.decode("utf-8"), parse_constant=lambda t: (_ for _ in ()).throw(ValueError(t)))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CardError(3, "E_VERIFY", f"drive task JSON invalid: {type(exc).__name__}") from exc
    if not isinstance(obj, dict):
        raise CardError(3, "E_VERIFY", "drive task JSON top-level must be object")
    tid = obj.get("tid", filename_tid)
    # 文件名中的 tid 与内容 tid 必须一致，避免用同名文件覆盖其它任务结果。
    if not isinstance(tid, str) or tid != filename_tid or not TID_RE.fullmatch(tid):
        raise CardError(3, "E_VERIFY", "drive task tid missing or mismatched with filename")
    return tid, validate_task_object(obj)


def execute_task(tid: str, task: Mapping[str, Any]) -> bytes:
    """执行教学任务并返回结果 JSON 字节；只生成 ping/echo 回执，不调用 shell 或子进程。"""
    command = task.get("command")
    if command == "ping":
        output = "pong"
    elif command == "echo":
        output = str(task.get("text", ""))
    else:
        raise CardError(3, "E_VERIFY", "unsupported task command")
    result = {"schema": 1, "tid": tid, "command": command, "status": "ok",
              "output": output, "completed_at": utc_now()}
    payload = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    # 日志只记任务 ID、命令名与结果长度，不打印 output 正文。
    emit_log("INFO", "task.done", 0, f"task executed command={command} output_chars={len(output)}",
             byte_count=len(payload), task_id=tid)
    return payload
```

条件：见卡头前提；邮件任务受 `bodyPreview` 长度限制，`echo` 上限 8192 字符；OneDrive 任务文件 1 B–1 MiB；不执行系统命令。
检测/噪声：本段无独立网络或系统事件；结果只进入内存供后续回传；日志仅记 task_id、命令名与长度，不含正文。

### 10. 邮件分支：delta 增量拉取、过滤与 sendMail 回传

本段实现 `MailChannel`：首轮用 `$select` 与 `$filter=receivedDateTime gt <LAST_TS>`，后续优先使用 `<STATE_FILE>` 中的 `@odata.deltaLink`；沿 `@odata.nextLink` 翻页，跳过 `@removed`、缺头、重复与非法任务，执行后 `POST sendMail` 回传，成功即标记 `processed` 并保存状态，全部页结束保存 `deltaLink`。

以下为 `graph_mail_onedrive_poll.py` 第 10/16 段。

```python
# graph_mail_onedrive_poll.py 第 10/16 段：邮件分支 delta 拉取、过滤与 sendMail 回传


class MailChannel:
    """Graph 邮件 delta 通道：拉取任务消息、过滤/执行并回传结果。"""

    def __init__(self, client: GraphClient, cfg: Config, state: StateStore) -> None:
        self.client, self.cfg, self.state = client, cfg, state

    def _initial_url(self) -> str:
        """无 deltaLink 时的首轮 URL：用状态或配置中的 last_ts 过滤新邮件。"""
        mail = self.state.data["mail"]
        last_ts = mail.get("last_ts") if isinstance(mail.get("last_ts"), str) and mail.get("last_ts") else self.cfg.last_ts
        return build_mail_delta_url(self.client.base_url, self.cfg.mailbox, self.cfg.folder, last_ts)

    def poll_once(self) -> int:
        """拉取一轮邮件 delta 并处理新任务；返回成功处理数，失败按 D02 抛 CardError。"""
        mail = self.state.data["mail"]
        saved_link = mail.get("delta_link")
        # deltaLink 自带状态与范围，必须与 graph_base 同源（build_url 校验）。
        url = self.client.build_url(saved_link) if isinstance(saved_link, str) and saved_link else self._initial_url()
        handled = 0
        for _page in range(MAX_DELTA_PAGES):
            _status, obj = self.client.request_json("GET", url)
            if not isinstance(obj, dict) or not isinstance(obj.get("value"), list):
                raise CardError(3, "E_VERIFY", "mail delta response missing value array")
            for message in obj["value"]:
                handled += self._handle_message(message)
            next_link, delta_link = obj.get("@odata.nextLink"), obj.get("@odata.deltaLink")
            if isinstance(next_link, str) and next_link:
                # 翻页期间不保存 deltaLink；先沿 nextLink 把本轮所有页处理完，避免漏消息。
                url = self.client.build_url(next_link)
                continue
            if isinstance(delta_link, str) and delta_link:
                self.client.build_url(delta_link)  # 仅做同源校验，不发额外请求
                mail["delta_link"] = delta_link
                break
            raise CardError(3, "E_VERIFY", "mail delta response has neither nextLink nor deltaLink")
        else:
            raise CardError(2, "E_INTERNAL", f"mail delta pagination exceeded {MAX_DELTA_PAGES} pages")
        # 轮末保存 deltaLink；单任务成功时在 _handle_message 已保存 processed 供重放去重。
        self.state.save()
        return handled

    def _handle_message(self, message: Any) -> int:
        """处理单条 delta 消息：跳过删除/无头/重复项，拒绝非法任务，成功回传时返回 1。"""
        if not isinstance(message, dict) or "@removed" in message:
            return 0
        headers = message_header_map(message)
        tid = headers.get("x-task-id", "")
        if not tid:
            emit_log("DEBUG", "mail.filtered", 0, "message without X-Task-Id skipped")
            return 0
        if not TID_RE.fullmatch(tid):
            # 头存在但格式非法：记录并跳过，避免毒丸消息反复进入执行路径。
            emit_log("WARN", "mail.rejected", 3, "X-Task-Id is not 16 lowercase hex",
                     err="E_VERIFY: invalid X-Task-Id header")
            return 0
        if self.state.is_processed("mail", tid):
            emit_log("DEBUG", "mail.filtered", 0, "duplicate task skipped", task_id=tid)
            return 0
        preview = message.get("bodyPreview") if isinstance(message.get("bodyPreview"), str) else ""
        try:
            task = parse_task_payload(preview)
        except CardError as exc:
            # 正文非 JSON、命令不支持或超长均记拒绝；不推进 processed，不阻断后续消息。
            emit_log("WARN", "mail.rejected", 3, "task payload rejected",
                     err=f"{exc.short}: {exc.message}", task_id=tid)
            return 0
        emit_log("INFO", "task.recv", 0, f"mail task accepted command={task['command']}",
                 byte_count=len(preview.encode("utf-8")), task_id=tid)
        result_bytes = execute_task(tid, task)
        # 先回传再标记 processed：sendMail 失败时抛出，下次 delta 重放可重试（至少一次）。
        self._send_receipt(tid, result_bytes)
        self.state.mark_processed("mail", tid)
        self.state.save()
        return 1

    def _send_receipt(self, tid: str, result_bytes: bytes) -> None:
        """POST sendMail 回传结果 JSON 文本；saveToSentItems=false 减少已发送项副本。"""
        path = f"/users/{urllib.parse.quote(self.cfg.mailbox, safe='@.')}/sendMail"
        payload = {
            "message": {
                "subject": f"CSKF result {tid}",
                "toRecipients": [{"emailAddress": {"address": self.cfg.mailbox}}],
                "body": {"contentType": "Text", "content": result_bytes.decode("utf-8")},
            },
            "saveToSentItems": False,
        }
        # 202 Accepted 无响应体；request_json 对空体返回 None，非 2xx 按 D02 映射抛错。
        status, _obj = self.client.request_json("POST", path, json_body=payload, task_id=tid)
        emit_log("INFO", "result.sent", 0,
                 f"sendMail accepted status={status} saveToSentItems=0 bytes={len(result_bytes)}",
                 byte_count=len(result_bytes), task_id=tid)
```

条件：见卡头前提；需要 Exchange 应用权限 `Mail.ReadWrite`、`Mail.Send` 且 `ApplicationAccessPolicy` 允许 `<MAILBOX>`；202 视为成功，401/403/404/429/5xx 按 D02 归类。
检测/噪声：Exchange 邮箱审计出现 `MailItemsAccessed`（delta 读取）与 `Send`（回传）；Graph 层可见 `/messages/delta` 周期请求、`nextLink` 翻页与 `/sendMail`；高频轮询表现为固定间隔的多次 delta 请求。

### 11. OneDrive 分支：目录 `eTag` 去重、下载与分片上传

本段实现 `OneDriveChannel`：列 `<CHANNEL_DIR>` 子项，只处理 `file` facet 的 `task-<16hex>.json`，按 `<STATE_FILE>` 的 `eTag`/`processed` 去重；下载 `/content` 后执行并按大小走小文件 PUT 或 `createUploadSession` 分片上传到 `outbox/result-<tid>.json`；失败取消会话且不更新状态。

以下为 `graph_mail_onedrive_poll.py` 第 11/16 段。

```python
# graph_mail_onedrive_poll.py 第 11/16 段：OneDrive 分支目录去重、下载与分片上传


class OneDriveChannel:
    """Graph OneDrive 通道：列目录、按 eTag 去重下载任务并把结果上传到 outbox。"""

    def __init__(self, client: GraphClient, cfg: Config, state: StateStore, *,
                 upload_threshold: int = UPLOAD_SESSION_THRESHOLD,
                 chunk_size: int = UPLOAD_CHUNK_SIZE) -> None:
        self.client, self.cfg, self.state = client, cfg, state
        self.upload_threshold, self.chunk_size = upload_threshold, chunk_size

    def _root(self) -> str:
        """通道根 URL `/sites/<SITE_ID>/drive/root:/<CHANNEL_DIR>`，末尾不带冒号。"""
        return build_drive_root_url(self.client.base_url, self.cfg.site_id, self.cfg.channel_dir)

    def poll_once(self) -> int:
        """列目录并按 eTag 处理任务文件；返回本轮新上传结果的任务数。"""
        root = self._root()
        _status, obj = self.client.request_json("GET", f"{root}:/children?$select={GRAPH_SELECT_DRIVE}")
        if not isinstance(obj, dict) or not isinstance(obj.get("value"), list):
            raise CardError(3, "E_VERIFY", "drive children response missing value array")
        etags = self.state.data["onedrive"]["etags"]
        handled = 0
        for item in obj["value"]:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            if not isinstance(name, str):
                continue
            match = TASK_FILE_RE.match(name)
            # 只接受 task-<16hex>.json 且带 file facet、无 folder facet 的项。
            if not match or "folder" in item or "file" not in item:
                continue
            etag = item.get("eTag")
            if not isinstance(etag, str) or not etag:
                emit_log("WARN", "file.rejected", 3, "drive item missing eTag", err="E_VERIFY: eTag missing")
                continue
            if etags.get(name) == etag:
                emit_log("DEBUG", "file.filtered", 0, "drive task unchanged eTag skipped")
                continue
            tid = match.group(1)
            if self.state.is_processed("onedrive", tid):
                # 已处理但 eTag 变化：只更新 eTag，避免每轮重复下载。
                etags[name] = etag
                self.state.save()
                emit_log("DEBUG", "file.filtered", 0, "drive task duplicate skipped", task_id=tid)
                continue
            content_path = f"{root}/{urllib.parse.quote(name, safe='')}:/content"
            raw = self.client.download_raw(content_path, task_id=tid)
            try:
                tid, task = parse_drive_task(raw, name)
            except CardError as exc:
                # 非法任务记拒绝并记录 eTag，避免毒丸文件每轮阻塞后续任务。
                emit_log("WARN", "file.rejected", 3, f"drive task rejected: {exc.message}",
                         err=f"{exc.short}: parse failed", task_id=tid)
                etags[name] = etag
                self.state.save()
                continue
            emit_log("INFO", "task.recv", 0, f"drive task accepted command={task['command']}",
                     byte_count=len(raw), task_id=tid)
            result_bytes = execute_task(tid, task)
            # 上传成功后才更新 eTag/processed；上传异常抛出，下一轮重新下载重试。
            self._upload_result(tid, result_bytes)
            etags[name] = etag
            self.state.mark_processed("onedrive", tid)
            self.state.save()
            handled += 1
        return handled

    def _upload_result(self, tid: str, data: bytes) -> None:
        """把结果 JSON 写到 outbox/result-<tid>.json：小文件直 PUT，大文件走上传会话分片。"""
        filename = f"result-{tid}.json"
        root = self._root()
        outbox_prefix = f"{root}/outbox/{urllib.parse.quote(filename, safe='')}"
        if len(data) <= self.upload_threshold:
            # 小文件单次 PUT，200/201 均视为成功。
            resp = self.client.request("PUT", f"{outbox_prefix}:/content",
                                       headers={"Content-Type": "application/json"}, raw_body=data, task_id=tid)
            self.client.raise_for_status(resp)
            emit_log("INFO", "upload.simple", 0, f"PUT outbox/{filename} status={resp.status}",
                     byte_count=len(data), task_id=tid)
            return
        # 大文件：创建上传会话，响应 uploadUrl 用于后续 PUT 分片（不带 Authorization）。
        _status, obj = self.client.request_json(
            "POST", f"{outbox_prefix}:/createUploadSession",
            json_body={"item": {"@microsoft.graph.conflictBehavior": "replace"}}, task_id=tid)
        upload_url = obj.get("uploadUrl") if isinstance(obj, dict) else None
        if not isinstance(upload_url, str) or not upload_url:
            raise CardError(3, "E_VERIFY", "createUploadSession response missing uploadUrl")
        ranges = list(iter_upload_ranges(len(data), self.chunk_size))
        emit_log("INFO", "upload.session", 0, f"upload session created chunks={len(ranges)} total={len(data)}",
                 byte_count=len(data), task_id=tid)
        try:
            for index, (start, end) in enumerate(ranges, 1):
                chunk = data[start:end + 1]
                resp = self.client.put_upload_chunk(upload_url, chunk, start, end, len(data), task_id=tid)
                self.client.raise_for_status(resp)
                emit_log("INFO", "upload.chunk", 0,
                         f"upload session chunk {index}/{len(ranges)} start={start} end={end} "
                         f"total={len(data)} status={resp.status}", byte_count=len(chunk), task_id=tid)
                if end + 1 >= len(data):
                    # 最后一片必须返回 200/201（最终 driveItem），202 说明服务端未收尾。
                    if resp.status not in (200, 201):
                        raise CardError(3, "E_VERIFY", f"final upload chunk returned HTTP {resp.status}")
                    break
        except CardError:
            # 任意分片失败都尽力取消会话，再原样抛出；状态不更新以便下一轮重试。
            self.client.cancel_upload_session(upload_url, task_id=tid)
            raise
```

条件：见卡头前提；`Sites.Selected` 仅对 `<SITE_ID>` 授予写权限；结果写到 `<CHANNEL_DIR>/outbox/`；小文件阈值默认 4 MiB、分片 320 KiB（`--mock` 用 1024 字节阈值与 1024 字节分片触发多片）；`/content` 重定向须为 HTTPS 或回环。
检测/噪声：SharePoint/OneDrive 审计出现 `FileAccessed`/`FileDownloaded`/`FileUploaded`/`FileModified`；Graph 层可见 `/children` 周期列目录、`createUploadSession` 与带 `Content-Range` 的多次 PUT；eTag 未变时只有列目录、无下载。

### 12. 轮询编排：令牌构建、双通道调度与状态写回

本段实现 `build_token_provider` 与 `run_channel`：组装令牌提供者（`--run` 读证书私钥，`--mock` 用内置签名器），每轮先邮件后 OneDrive，轮末保存状态并记 `poll.tick`；异常 `CardError` 直接上抛由 `main` 记 `fatal`，Ctrl+C 保存状态后返回 0。

以下为 `graph_mail_onedrive_poll.py` 第 12/16 段。

```python
# graph_mail_onedrive_poll.py 第 12/16 段：令牌构建与双通道轮询编排


def build_token_provider(cfg: Config, transport: Any, *, signer: Optional[Callable[[bytes], bytes]] = None,
                         sleep: Callable[[float], None] = time.sleep) -> TokenProvider:
    """按配置组装 TokenProvider；提供证书私钥时优先加载 RS256 签名器，否则由令牌层判断 secret 降级。"""
    token_url = f"{cfg.entra_token_base}/{cfg.tenant_id}/oauth2/v2.0/token"
    chosen_signer = signer
    if chosen_signer is None and cfg.cert_key_file:
        # 仅 --run 且提供 CSKF_CERT_KEY_FILE 时读取 PEM；失败在联网前按 E_VERIFY/E_PERM 退出。
        chosen_signer = load_cert_signer(cfg.cert_key_file)
    return TokenProvider(token_url, cfg.client_id, cfg.cert_thumbprint, f"{cfg.graph_base}/.default",
                         transport, signer=chosen_signer, client_secret=cfg.client_secret,
                         allow_client_secret=cfg.allow_client_secret, sleep=sleep)


def run_channel(cfg: Config, transport: Any, *, store: Optional[StateStore] = None,
                max_polls: Optional[int] = None, poll_interval: Optional[int] = None,
                signer: Optional[Callable[[bytes], bytes]] = None,
                upload_threshold: int = UPLOAD_SESSION_THRESHOLD,
                chunk_size: int = UPLOAD_CHUNK_SIZE) -> int:
    """运行轮询主循环：每轮执行邮件与 OneDrive 分支并保存状态，返回 D02 退出码。"""
    # 外部传入 store（--mock/自检）时复用其状态，否则加载 <STATE_FILE> 磁盘状态。
    if store is None:
        state_store = StateStore(cfg.state_file)
        state_store.load(cfg.last_ts)
    else:
        state_store = store
        if not state_store.loaded:
            state_store.load(cfg.last_ts)
    tokens = build_token_provider(cfg, transport, signer=signer)
    client = GraphClient(cfg.graph_base, tokens, transport)
    mail = MailChannel(client, cfg, state_store)
    drive = OneDriveChannel(client, cfg, state_store, upload_threshold=upload_threshold, chunk_size=chunk_size)
    limit = cfg.max_polls if max_polls is None else max_polls
    interval = cfg.poll_interval if poll_interval is None else poll_interval
    ticks = 0
    try:
        while True:
            # limit=0 表示 --run 持续轮询直到 Ctrl+C；--mock 由调用方传有限轮次。
            if limit > 0 and ticks >= limit:
                break
            ticks += 1
            started = time.monotonic()
            # 同一轮串行执行两分支：邮件失败直接上抛，避免带病状态继续写回。
            mail_count = mail.poll_once()
            drive_count = drive.poll_once()
            state_store.save()
            emit_log("INFO", "poll.tick", 0,
                     f"tick={ticks} mail_tasks={mail_count} drive_tasks={drive_count}",
                     duration_ms=int((time.monotonic() - started) * 1000))
            if limit > 0 and ticks >= limit:
                break
            # 仅轮与轮之间休眠；429 的 Retry-After 退避由 GraphClient 内部处理。
            if interval > 0:
                time.sleep(interval)
    except KeyboardInterrupt:
        state_store.save()
        emit_log("INFO", "poll.stop", 0, f"interrupted after ticks={ticks}")
        return EXIT_OK
    emit_log("INFO", "poll.done", 0, f"completed ticks={ticks}")
    return EXIT_OK
```

条件：见卡头前提；`--run` 使用 `<STATE_FILE>` 磁盘状态并持续轮询（`--max-polls 0`），`--mock` 传内存 `StateStore`、有限轮次与间隔 0；首次令牌获取失败在分支执行前退出。
检测/噪声：每轮产生令牌获取（缓存有效时复用）、邮件 delta 与 OneDrive 列目录请求，默认间隔 30 秒；日志 `poll.tick` 含轮次与任务数；Ctrl+C 保存状态后退出 0。

### 13. 回环 mock 租户：令牌、邮件 delta/sendMail、OneDrive 与分片端点

本段实现 `MockState` 与 `make_mock_handler`：在 `127.0.0.1:<LOCAL_PORT>` 模拟令牌端点（校验 `client_credentials`/`scope` 与证书断言 JWT 关键字段）、两页邮件 delta 与 `deltaLink`、`sendMail`、OneDrive 列目录/下载/小文件 PUT、`createUploadSession` 与分片 PUT/DELETE；`log_message` 置空避免请求行入日志，并支持注入一次 401 与一次带 `Retry-After: 1` 的 429。

以下为 `graph_mail_onedrive_poll.py` 第 13/16 段。

```python
# graph_mail_onedrive_poll.py 第 13/16 段：回环 mock 租户


@dataclass
class MockState:
    """回环 mock 内存租户状态：记录令牌/请求计数、回传邮件、下载与上传结果供断言。"""

    tenant_id: str
    client_id: str
    thumbprint: str
    token_url: str
    graph_base: str
    mailbox: str
    folder: str
    site_id: str
    channel_dir: str
    origin: str = ""
    mail_tid: str = "0f1e2d3c4b5a6978"
    drive_tid: str = "1a2b3c4d5e6f7081"
    access_token: str = "lab.mock.access.token"
    issued_tokens: int = 0
    delta_calls: int = 0
    sent_mail: list[dict[str, Any]] = field(default_factory=list)
    downloads: list[str] = field(default_factory=list)
    uploads: dict[str, bytes] = field(default_factory=dict)
    upload_sessions: dict[str, dict[str, Any]] = field(default_factory=dict)
    next_upload_id: int = 1
    fault_queues: list[tuple[str, str, int, dict[str, str]]] = field(default_factory=list)


def mock_drive_task_bytes(state: MockState) -> bytes:
    """mock 的 task 文件：echo 文本 1500 字符，结果略大于 1024 字节以触发多片上传会话。"""
    payload = {"tid": state.drive_tid, "command": "echo", "text": "D" * 1500}
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _pop_fault(state: MockState, method: str, path: str) -> Optional[tuple[int, dict[str, str]]]:
    """按注入顺序弹出首个匹配（方法 + 路径子串）的故障；无匹配返回 None。"""
    for index, (f_method, f_path, f_status, f_headers) in enumerate(state.fault_queues):
        if f_method == method and f_path in path:
            state.fault_queues.pop(index)
            return f_status, f_headers
    return None


def make_mock_handler(state: MockState) -> type:
    """返回绑定 state 的 BaseHTTPRequestHandler 子类；请求线程共享内存状态。"""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            # 默认实现会把含 delta token/upload 查询串的请求行写 stderr；mock 静默。
            return

        def _send(self, status: int, body: bytes, content_type: str,
                  extra: Optional[dict[str, str]] = None) -> None:
            """写响应：固定 Content-Type/Content-Length，附加 Retry-After 等头后输出 body。"""
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _json(self, status: int, obj: Any = None, extra: Optional[dict[str, str]] = None) -> None:
            """序列化 JSON 响应；obj=None 时写空 body（202/204/429）。"""
            raw = b"" if obj is None else json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._send(status, raw, "application/json; charset=utf-8", extra)

        def _body(self) -> bytes:
            """读取 Content-Length 请求体；超 16 MiB 抛 ValueError 由入口转 413。"""
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                length = 0
            if length < 0 or length > 16 * 1024 * 1024:
                raise ValueError("mock request body too large")
            return self.rfile.read(length) if length else b""

        def _token(self) -> None:
            """模拟令牌端点：校验 grant_type/scope/client_id 与断言 JWT 头/载荷关键字段。"""
            try:
                form = urllib.parse.parse_qs(self._body().decode("ascii"), keep_blank_values=True)
            except (UnicodeDecodeError, ValueError):
                self._json(401, {"error": "invalid_client"}); return
            one = lambda key: (form.get(key) or [""])[0]  # noqa: E731
            if (one("grant_type") != "client_credentials" or one("client_id") != state.client_id
                    or one("scope") != f"{state.graph_base}/.default"):
                self._json(401, {"error": "invalid_request"}); return
            assertion = one("client_assertion")
            # mock 只接受证书断言路径，不演示 client secret 降级。
            if (not assertion or one("client_assertion_type")
                    != "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"):
                self._json(401, {"error": "invalid_client"}); return
            try:
                h_b64, p_b64, _sig = assertion.split(".", 2)
                header = json.loads(b64url_decode(h_b64).decode("utf-8"))
                claims = json.loads(b64url_decode(p_b64).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                self._json(401, {"error": "invalid_client"}); return
            now, expected = int(time.time()), b64url_encode(bytes.fromhex(state.thumbprint))
            # 校验关键字段与真实 Entra 一致：RS256/JWT、x5t、aud/iss/sub、jti、nbf/exp。
            valid = (isinstance(header, dict) and header.get("alg") == "RS256" and header.get("typ") == "JWT"
                     and header.get("x5t") == expected and isinstance(claims, dict)
                     and claims.get("aud") == state.token_url and claims.get("iss") == state.client_id
                     and claims.get("sub") == state.client_id and isinstance(claims.get("jti"), str)
                     and bool(claims.get("jti")) and isinstance(claims.get("exp"), int)
                     and claims.get("exp", 0) > now and isinstance(claims.get("nbf"), int)
                     and claims.get("nbf", 0) <= now + ASSERTION_CLOCK_SKEW_SEC)
            if not valid:
                self._json(401, {"error": "invalid_client"}); return
            state.issued_tokens += 1
            self._json(200, {"token_type": "Bearer", "expires_in": 3600, "access_token": state.access_token},
                       {"Cache-Control": "no-store"})

        def _upload(self, method: str, path: str) -> None:
            """uploadUrl 端点：按 Content-Range 写缓冲，收齐返回 201；DELETE 取消会话。"""
            sid = path[len("/upload/"):]
            session = state.upload_sessions.get(sid)
            if session is None:
                self._json(404, {"error": {"code": "itemNotFound"}}); return
            if method == "DELETE":
                state.upload_sessions.pop(sid, None)
                self._send(204, b"", "application/json"); return
            if method != "PUT":
                self._json(405, {"error": {"code": "methodNotAllowed"}}); return
            match = CONTENT_RANGE_RE.match(self.headers.get("Content-Range", ""))
            body = self._body()
            if not match:
                self._json(400, {"error": {"code": "invalidRequest"}}); return
            start, end, total = int(match.group(1)), int(match.group(2)), int(match.group(3))
            if start > end or end >= total or len(body) != end - start + 1:
                self._json(400, {"error": {"code": "invalidRequest"}}); return
            buffer: bytearray = session["buffer"]
            # 按偏移写入：允许乱序到达，最终重组成完整文件。
            if len(buffer) < end + 1:
                buffer.extend(b"\x00" * (end + 1 - len(buffer)))
            buffer[start:end + 1] = body
            session["chunks"].append({"start": start, "end": end, "total": total})
            if end + 1 >= total:
                state.uploads[session["name"]] = bytes(buffer)
                session["completed"] = True
                self._json(201, {"name": session["name"], "size": total, "eTag": '"mock-out-etag-1"'})
            else:
                self._json(202)
```
```python

        def _dispatch(self, method: str) -> None:
            """分发：令牌/上传端点免 Bearer；Graph 路由先注入故障再校验 Bearer 并匹配路径。"""
            parts = urllib.parse.urlsplit(self.path)
            path, query = urllib.parse.unquote(parts.path), urllib.parse.parse_qs(parts.query, keep_blank_values=True)
            if method == "POST" and path == f"/{state.tenant_id}/oauth2/v2.0/token":
                self._token(); return
            if path.startswith("/upload/"):
                self._upload(method, path); return
            # 故障注入在鉴权前：模拟过期令牌 401 与限流 429，客户端应按协议刷新/退避。
            fault = _pop_fault(state, method, path)
            if fault is not None:
                status, extra = fault
                self._json(status, None if status == 429 else {"error": {"code": "MockFault"}}, extra); return
            base_path = urllib.parse.urlsplit(state.graph_base).path
            if not path.startswith(base_path + "/"):
                self._json(404, {"error": {"code": "NotFound"}}); return
            if self.headers.get("Authorization", "") != f"Bearer {state.access_token}":
                self._json(401, {"error": {"code": "InvalidAuthenticationToken"}}); return
            rel = path[len(base_path):]
            delta_path = f"/users/{state.mailbox}/mailFolders('{state.folder}')/messages/delta"
            # 邮件 delta：首轮返回一页任务（含 nextLink）；page2 与后续 token 请求返回空 + deltaLink。
            if method == "GET" and rel == delta_path:
                state.delta_calls += 1
                delta_url = f"{state.graph_base}{delta_path}?token=delta1"
                if "token" in query or "skiptoken" in query:
                    self._json(200, {"value": [], "@odata.deltaLink": delta_url}); return
                select, filt = (query.get("$select") or [""])[0], (query.get("$filter") or [""])[0]
                if "internetMessageHeaders" not in select or not filt.startswith("receivedDateTime gt "):
                    self._json(400, {"error": {"code": "InvalidRequest"}}); return
                message = {"id": "AAMkAG-mock-mail-0001", "subject": "CSKF lab task",
                           "bodyPreview": json.dumps({"command": "ping"}),
                           "internetMessageHeaders": [{"name": "X-Task-Id", "value": state.mail_tid}],
                           "receivedDateTime": "2026-01-02T03:04:05Z"}
                self._json(200, {"value": [message],
                                 "@odata.nextLink": f"{state.graph_base}{delta_path}?$skiptoken=page2"}); return
            # sendMail：校验 message/body/toRecipients，记录回传并返回 202 空体。
            if method == "POST" and rel == f"/users/{state.mailbox}/sendMail":
                try:
                    obj = json.loads(self._body().decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    self._json(400, {"error": {"code": "InvalidRequest"}}); return
                message = obj.get("message") if isinstance(obj, dict) else None
                body = message.get("body") if isinstance(message, dict) else None
                to = message.get("toRecipients") if isinstance(message, dict) else None
                if (not isinstance(body, dict) or not isinstance(body.get("content"), str)
                        or not isinstance(to, list) or not to):
                    self._json(400, {"error": {"code": "InvalidRequest"}}); return
                state.sent_mail.append({"subject": str(message.get("subject", "")), "to": to,
                                        "content": body["content"],
                                        "save_to_sent": bool(obj.get("saveToSentItems", True))})
                self._json(202); return
            root_rel = f"/sites/{state.site_id}/drive/root:/{state.channel_dir}"
            # 列目录：1 个 task 文件项，含 file facet 与固定 eTag。
            if method == "GET" and rel == f"{root_rel}:/children":
                task_bytes = mock_drive_task_bytes(state)
                self._json(200, {"value": [{"name": f"task-{state.drive_tid}.json", "eTag": '"etag-1"',
                                            "lastModifiedDateTime": "2026-01-02T03:04:06Z", "size": len(task_bytes),
                                            "file": {"mimeType": "application/json"}}]}); return
            if method == "GET" and rel == f"{root_rel}/task-{state.drive_tid}.json:/content":
                state.downloads.append(f"task-{state.drive_tid}.json")
                self._send(200, mock_drive_task_bytes(state), "application/json; charset=utf-8"); return
            outbox_prefix = f"{root_rel}/outbox/"
            # 小文件 PUT 直接写 outbox。
            if method == "PUT" and rel.startswith(outbox_prefix) and rel.endswith(":/content"):
                filename, data = rel[len(outbox_prefix):-len(":/content")], self._body()
                state.uploads[filename] = data
                self._json(201, {"name": filename, "size": len(data), "eTag": '"mock-out-etag-1"'}); return
            if method == "POST" and rel.startswith(outbox_prefix) and rel.endswith(":/createUploadSession"):
                filename = rel[len(outbox_prefix):-len(":/createUploadSession")]
                sid, state.next_upload_id = str(state.next_upload_id), state.next_upload_id + 1
                state.upload_sessions[sid] = {"name": filename, "buffer": bytearray(), "chunks": []}
                self._json(200, {"uploadUrl": f"{state.origin}/upload/{sid}",
                                 "expirationDateTime": "2026-12-23T09:00:00Z"}); return
            self._json(404, {"error": {"code": "itemNotFound"}})

        def _entry(self, method: str) -> None:
            """统一异常兜底：坏 JSON/大请求 413，其他 mock 内部异常 500 且不回显堆栈。"""
            try:
                self._dispatch(method)
            except ValueError as exc:
                self._json(413, {"error": {"code": "InvalidRequest", "message": str(exc)}})
            except Exception:
                self._json(500, {"error": {"code": "MockError"}})

        def do_GET(self) -> None: self._entry("GET")

        def do_POST(self) -> None: self._entry("POST")

        def do_PUT(self) -> None: self._entry("PUT")

        def do_DELETE(self) -> None: self._entry("DELETE")

    return Handler
```

条件：见卡头前提；mock 只绑定 `127.0.0.1:<LOCAL_PORT>`，不校验真实证书签名（仅检查 JWT 字段与结构），只用于离线教学，不能替代测试租户验证。
检测/噪声：本机回环出现 `/token`、`/v1.0/...`、`/upload/...` HTTP 连接且结束后关闭监听；`log_message` 置空不打印请求行；429 注入产生约 1 秒退避。

### 14. 回环 mock 场景：故障注入、两轮轮询与不变量核对

本段实现 `prepare_mock_config` 与 `run_mock`：强制回环基址，启动 mock 并注入一次 401 与一次 `Retry-After: 1` 的 429，使用真实 `UrllibTransport` 与内存 `StateStore` 跑两轮轮询，断言令牌发放 ≥2、delta 成功调用 ≥3（401 重放首屏、429 退避后翻页、第二轮 deltaLink）、仅 1 封 `sendMail` 回传、OneDrive 仅下载一次且经 ≥2 片上传会话完成；失败按 `E_VERIFY` 退出 3，`finally` 关闭监听。

以下为 `graph_mail_onedrive_poll.py` 第 14/16 段。

```python
# graph_mail_onedrive_poll.py 第 14/16 段：回环 mock 场景与不变量核对


def prepare_mock_config(cfg: Config) -> Config:
    """强制把 mock 基址改为回环并清空 secret 路径，保证 --mock 不访问外部网络。"""
    port = cfg.local_port
    return replace(cfg, entra_token_base=f"http://127.0.0.1:{port}", graph_base=f"http://127.0.0.1:{port}/v1.0",
                   cert_key_file="", client_secret="", allow_client_secret=False)


def run_mock(cfg: Config) -> int:
    """启动回环 mock 跑两轮完整通道并核对不变量；失败抛 E_VERIFY(3)，成功打印汇总并返回 0。"""
    mock_cfg = prepare_mock_config(cfg)
    state = MockState(tenant_id=mock_cfg.tenant_id, client_id=mock_cfg.client_id,
                      thumbprint=mock_cfg.cert_thumbprint,
                      token_url=f"{mock_cfg.entra_token_base}/{mock_cfg.tenant_id}/oauth2/v2.0/token",
                      graph_base=mock_cfg.graph_base, mailbox=mock_cfg.mailbox, folder=mock_cfg.folder,
                      site_id=mock_cfg.site_id, channel_dir=mock_cfg.channel_dir)
    # 注入顺序：首个 delta 401（触发令牌刷新一次），重试 429 + Retry-After: 1（触发退避）。
    state.fault_queues.extend([("GET", "/messages/delta", 401, {}),
                               ("GET", "/messages/delta", 429, {"Retry-After": "1"})])
    try:
        server = ThreadingHTTPServer(("127.0.0.1", mock_cfg.local_port), make_mock_handler(state))
    except OSError as exc:
        raise CardError(4, "E_PERM", f"cannot bind 127.0.0.1:{mock_cfg.local_port}: {type(exc).__name__}") from exc
    # origin 由实际监听端口生成，uploadUrl 与 deltaLink 都基于它，保证与客户端 base 同源。
    state.origin = f"http://127.0.0.1:{server.server_port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True, name="graph-mock")
    thread.start()

    def require(condition: bool, message: str) -> None:
        # 场景不变量失败统一抛 CardError(3, E_VERIFY)。
        if not condition:
            raise CardError(3, "E_VERIFY", f"mock invariant failed: {message}")

    try:
        transport = UrllibTransport()
        store = StateStore(None)  # mock 使用内存状态，不触碰 <STATE_FILE>
        store.load(mock_cfg.last_ts)
        max_polls = mock_cfg.max_polls if mock_cfg.max_polls > 0 else 2
        run_channel(mock_cfg, transport, store=store, max_polls=max_polls, poll_interval=0,
                    signer=lab_mock_signer(mock_cfg.cert_thumbprint), upload_threshold=1024, chunk_size=1024)
        # 1) 令牌与 delta：首次获取 + 401 后刷新至少 2 次；成功 delta 覆盖 401 重放首屏、429 重试翻页与第二轮 token 链接（共 3 次）。
        require(state.issued_tokens >= 2, f"expected >=2 token issues, got {state.issued_tokens}")
        require(state.delta_calls >= 3, f"expected >=3 delta calls, got {state.delta_calls}")
        # 2) 邮件：只回传 1 封，结果为 ping→pong，saveToSentItems=false，deltaLink 与 processed 已保存。
        require(len(state.sent_mail) == 1, f"expected 1 sent mail, got {len(state.sent_mail)}")
        sent = state.sent_mail[0]
        require(sent["subject"] == f"CSKF result {state.mail_tid}" and sent["save_to_sent"] is False,
                "sent mail subject/saveToSentItems mismatch")
        sent_result = json.loads(sent["content"])
        require(sent_result.get("tid") == state.mail_tid and sent_result.get("output") == "pong",
                "sent result JSON mismatch")
        delta_link = store.data["mail"].get("delta_link", "")
        require(isinstance(delta_link, str) and "token=delta1" in delta_link, "mail deltaLink not persisted")
        require(store.is_processed("mail", state.mail_tid), "mail task id not marked processed")
        # 3) OneDrive：两轮只下载一次（eTag 去重），结果经 ≥2 片上传会话完成，状态已保存。
        task_name, result_name = f"task-{state.drive_tid}.json", f"result-{state.drive_tid}.json"
        require(state.downloads == [task_name], "drive task must be downloaded exactly once across ticks")
        require(store.data["onedrive"]["etags"].get(task_name) == '"etag-1"', "drive eTag not persisted")
        require(result_name in state.uploads, "drive result was not uploaded to outbox")
        upload_result = json.loads(state.uploads[result_name].decode("utf-8"))
        require(upload_result.get("tid") == state.drive_tid and upload_result.get("output") == "D" * 1500,
                "uploaded drive result JSON mismatch")
        require(any(len(s["chunks"]) >= 2 and s.get("completed") for s in state.upload_sessions.values()),
                "upload session did not complete in >=2 chunks")
        require(store.is_processed("onedrive", state.drive_tid), "drive task id not marked processed")
    finally:
        # 无论断言是否失败都关闭监听线程，避免退出后端口仍占用。
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    summary = (f"token_issued={state.issued_tokens} delta_calls={state.delta_calls} "
               f"mail_sent={len(state.sent_mail)} drive_uploads={len(state.uploads)}")
    emit_log("INFO", "mock.done", 0, f"loopback mock scenario verified: {summary}")
    print(f"mock ok: {summary}")
    return EXIT_OK
```

条件：仅在隔离靶场或本机回环运行；`--mock` 使用回环 `<LOCAL_PORT>`、内存状态与 `lab_mock_signer`，不需要证书、真实租户或 `cryptography`；端口占用按 `E_PERM` 退出 4，429 注入会休眠约 1 秒。
检测/噪声：全流程只访问 `127.0.0.1:<LOCAL_PORT>`，不写 `<STATE_FILE>` 或任务目录；结束关闭监听；`mock ok` 汇总不含 URL 查询串、令牌、断言或正文。

### 15. 离线自检：内存传输桩、协议断言与脱敏验证

本段提供 `ScriptedTransport`、`expect_card_error`、`selftest_checks` 与 `run_selftest`，覆盖严格 JSON、URL/时间、四层配置优先级与错误码、断言 JWT 结构、令牌缓存与 401 刷新一次、429 `Retry-After`、任务解析与安全回执、delta/children URL、分片范围、状态校验与日志脱敏；自检日志重定向到内存，仅输出 `self-check ok` 与 `selftest.ok`。

以下为 `graph_mail_onedrive_poll.py` 第 15/16 段。

```python
# graph_mail_onedrive_poll.py 第 15/16 段：离线自检


class ScriptedTransport:
    """内存脚本传输桩：不打开套接字；按 (方法, URL 子串) 队列返回 HttpResponse 并记录调用。"""

    def __init__(self, script: dict[tuple[str, str], list[Any]]) -> None:
        # 复制队列避免自检多次运行互相消耗；calls 保存方法、去查询串 URL、头与体供检查。
        self.script = {key: list(value) for key, value in script.items()}
        self.calls: list[dict[str, Any]] = []

    def request(self, method: str, url: str, *, headers: Optional[dict[str, str]] = None,
                body: Optional[bytes] = None, timeout: Optional[float] = None) -> HttpResponse:
        """消费匹配 (method, URL 子串) 的脚本项；队列耗尽或未匹配抛 AssertionError。"""
        self.calls.append({"method": method, "url": strip_query(url), "headers": dict(headers or {}), "body": body})
        for key, queue in self.script.items():
            if key[0] != method or key[1] not in url:
                continue
            if not queue:
                raise AssertionError(f"scripted queue exhausted for {key}")
            item = queue.pop(0)
            result = item(url, headers, body) if callable(item) else item
            if isinstance(result, HttpResponse):
                return result
            raise AssertionError("scripted item is not HttpResponse")
        raise AssertionError(f"unexpected scripted call {method} {strip_query(url)}")


def expect_card_error(code: int, short: str, fn: Callable[[], Any]) -> CardError:
    """断言 fn() 抛出指定退出码与短码的 CardError；未抛出或码不符抛 AssertionError。"""
    try:
        fn()
    except CardError as exc:
        if exc.code != code or exc.short != short:
            raise AssertionError(f"expected ({code}, {short}), got ({exc.code}, {exc.short})") from None
        return exc
    raise AssertionError(f"expected CardError({code}, {short}) but nothing was raised")


def selftest_checks() -> None:
    """离线断言集合；纯内存，不联网、不导入 cryptography、不读写磁盘且不需要证书。"""
    # 1) 严格 JSON：BOM、重复键、NaN、顶层数组、超 1 MiB 与坏语法均按 E_JSON 拒绝。
    for bad in (b'\xef\xbb\xbf{"a":1}', b'{"a":1,"a":2}', b'{"a":NaN}', b"[1,2]",
                b'{"a":"' + b"x" * MAX_CONFIG_BYTES + b'"}', b"not-json"):
        expect_card_error(3, "E_JSON", lambda raw=bad: parse_json_config_bytes(raw))
    assert parse_json_config_bytes(b'{"a":1}') == {"a": 1}
    # 2) URL/时间：时区规范化、明文 http 限回环、strip_query 丢弃查询串。
    assert parse_rfc3339_utc("2026-01-02T03:04:05+08:00") == "2026-01-01T19:04:05Z"
    expect_card_error(1, "E_ARG", lambda: parse_rfc3339_utc("2026-01-02T03:04:05"))
    expect_card_error(1, "E_ARG", lambda: validate_base_url("http://10.0.0.5:8080", "x", allow_path=False))
    assert validate_base_url("https://graph.lab.test/v1.0/", "x", allow_path=True) == "https://graph.lab.test/v1.0"
    assert "hidden" not in strip_query("https://h.lab.test/v1.0/p?token=hidden#f")
    # 3) 四层优先级与错误码分流：CLI > env > JSON > default；类型错 E_VERIFY，范围错 E_ARG。
    assert build_config({"mode": "mock", "mailbox": "cli@lab.test"}, {"mailbox": "json@lab.test"},
                        {"CSKF_MAILBOX": "env@lab.test"}).mailbox == "cli@lab.test"
    assert build_config({"mode": "mock"}, {"mailbox": "json@lab.test"},
                        {"CSKF_MAILBOX": "env@lab.test"}).mailbox == "env@lab.test"
    assert build_config({"mode": "mock"}, {"mailbox": "json@lab.test"}, {}).mailbox == "json@lab.test"
    assert build_config({"mode": "mock"}, {}, {}).mailbox == DEFAULT_MAILBOX
    expect_card_error(3, "E_VERIFY", lambda: build_config({"mode": "mock"}, {"local_port": "8080"}, {}))
    expect_card_error(3, "E_VERIFY", lambda: build_config({"mode": "mock"}, {}, {"CSKF_LOCAL_PORT": "abc"}))
    expect_card_error(1, "E_ARG", lambda: build_config({"mode": "mock"}, {}, {"CSKF_LOCAL_PORT": "70000"}))
    expect_card_error(1, "E_ARG", lambda: build_config({"mode": "run"}, {}, {}))
    expect_card_error(1, "E_ARG", lambda: parse_args([]))
    expect_card_error(1, "E_ARG", lambda: parse_args(["--run", "--mock"]))
    expect_card_error(1, "E_ARG", lambda: parse_args(["--mock", "--client-secret", "x"]))
    assert parse_args(["--help"]).get("help") is True
    # 4) 证书断言 JWT：RS256 头、x5t 是 20 字节指纹的 base64url，aud/iss/sub/jti/nbf/exp 合规。
    tp = DEFAULT_CERT_THUMBPRINT
    assertion = build_assertion_jwt(DEFAULT_CLIENT_ID, "http://127.0.0.1:8080/tenant/oauth2/v2.0/token",
                                    tp, 1766000000.0, lab_mock_signer(tp))
    header_b64, claims_b64, sig_b64 = assertion.split(".")
    header = json.loads(b64url_decode(header_b64).decode("ascii"))
    claims = json.loads(b64url_decode(claims_b64).decode("ascii"))
    assert header["alg"] == "RS256" and header["typ"] == "JWT" and header["x5t"] == b64url_encode(bytes.fromhex(tp))
    assert claims["aud"].endswith("/oauth2/v2.0/token") and claims["iss"] == DEFAULT_CLIENT_ID
    assert claims["sub"] == DEFAULT_CLIENT_ID and claims["jti"] and claims["exp"] - claims["iat"] == ASSERTION_LIFETIME_SEC
    assert claims["nbf"] <= claims["iat"] and b64url_decode(sig_b64).startswith(b"lab-mock:")
    # 5) 令牌缓存 + Graph 401 刷新一次 + 429 Retry-After：脚本响应断言调用次数与休眠值。
    token_url = "http://127.0.0.1:8080/11111111-1111-1111-1111-111111111111/oauth2/v2.0/token"
    token_ok = HttpResponse(200, json.dumps({"token_type": "Bearer", "expires_in": 3600,
                                             "access_token": "lab.test.token.value"}).encode("utf-8"),
                            {"content-type": "application/json"})
    transport = ScriptedTransport({
        ("POST", "oauth2/v2.0/token"): [token_ok, token_ok],
        ("GET", "/users/probe"): [HttpResponse(401, b'{"error":{"code":"InvalidAuthenticationToken"}}', {}),
                                  HttpResponse(429, b"", {"retry-after": "1"}),
                                  HttpResponse(200, b'{"value":[]}', {"content-type": "application/json"})],
    })
    sleeps: list[float] = []
    tokens = TokenProvider(token_url, DEFAULT_CLIENT_ID, tp, f"{DEFAULT_GRAPH_BASE}/.default", transport,
                           signer=lab_mock_signer(tp), sleep=sleeps.append)
    client = GraphClient(DEFAULT_GRAPH_BASE, tokens, transport, sleep=sleeps.append)
    status, body_obj = client.request_json("GET", "/users/probe")
    assert status == 200 and body_obj == {"value": []} and sleeps == [1.0]
    assert sum(1 for c in transport.calls if "oauth2/v2.0/token" in c["url"]) == 2
    assert sum(1 for c in transport.calls if "/users/probe" in c["url"]) == 3
    # 缓存：到期前再次 get_token 不发新请求；Authorization 头不出现在记录 URL 中。
    assert tokens.get_token() == "lab.test.token.value"
    assert sum(1 for c in transport.calls if "oauth2/v2.0/token" in c["url"]) == 2
    assert all("Bearer " not in c["url"] for c in transport.calls)
    # 6) 任务：仅 ping/echo；坏 JSON/非法命令/超长/文件名 tid 不一致均拒绝；结果结构正确。
    assert parse_task_payload('{"command":"ping"}')["command"] == "ping"
    expect_card_error(3, "E_VERIFY", lambda: parse_task_payload('{"command":"shell","cmd":"id"}'))
    expect_card_error(3, "E_VERIFY", lambda: parse_task_payload("not json"))
    expect_card_error(3, "E_VERIFY", lambda: validate_task_object({"command": "echo", "text": "x" * (MAX_ECHO_CHARS + 1)}))
    tid = "0f1e2d3c4b5a6978"
    result = json.loads(execute_task(tid, {"command": "echo", "text": "lab"}).decode("utf-8"))
    assert result["tid"] == tid and result["output"] == "lab" and result["status"] == "ok"
    assert message_header_map({"internetMessageHeaders": [{"name": "x-task-id", "value": tid}]})["x-task-id"] == tid
    dname = f"task-{tid}.json"
    dtid, dtask = parse_drive_task(json.dumps({"tid": tid, "command": "ping"}).encode("utf-8"), dname)
    assert dtid == tid and dtask["command"] == "ping"
    expect_card_error(3, "E_VERIFY", lambda: parse_drive_task(
        json.dumps({"tid": "ffffffffffffffff", "command": "ping"}).encode("utf-8"), dname))
    # 7) URL 与分片范围：$select/$filter 齐全；2×320KiB+10 分 3 片且末尾含端点。
    delta_url = build_mail_delta_url(DEFAULT_GRAPH_BASE, DEFAULT_MAILBOX, "Inbox", "2026-01-01T00:00:00Z")
    assert "mailFolders('Inbox')/messages/delta" in delta_url and f"$select={GRAPH_SELECT_MAIL}" in delta_url
    assert "$filter=receivedDateTime%20gt%202026-01-01T00:00:00Z" in delta_url
    assert build_drive_root_url(DEFAULT_GRAPH_BASE, DEFAULT_SITE_ID, DEFAULT_CHANNEL_DIR).endswith(
        "/drive/root:/cskf-lab-channel")
    ranges = list(iter_upload_ranges(UPLOAD_CHUNK_SIZE * 2 + 10, UPLOAD_CHUNK_SIZE))
    assert len(ranges) == 3 and ranges[0] == (0, UPLOAD_CHUNK_SIZE - 1)
    assert ranges[-1][1] == UPLOAD_CHUNK_SIZE * 2 + 9 and content_range_header(0, 1023, 2048) == "bytes 0-1023/2048"
    # 8) 状态与日志脱敏：内存态去重；坏状态拒绝；日志行含 *** 且不含令牌原文。
    store = StateStore(None)
    store.load(DEFAULT_LAST_TS)
    assert not store.is_processed("mail", tid)
    store.mark_processed("mail", tid)
    assert store.is_processed("mail", tid)
    expect_card_error(3, "E_VERIFY", lambda: validate_state_obj({"schema": 1, "mail": {}, "onedrive": {}}))
    fake_secret = "lab.test.token.value"
    SECRETS.add(fake_secret)
    sink = io.StringIO()
    emit_log("ERROR", "fatal", 3, f"token={fake_secret} path=/v1.0/x?token=hidden", stream=sink)
    raw_line = sink.getvalue().strip()
    log_obj = json.loads(raw_line)
    assert fake_secret not in raw_line and "***" in raw_line
    assert log_obj["component"] == COMPONENT and log_obj["rc"] == 3 and log_obj["session_id"] == ""


def run_selftest() -> int:
    """执行离线自检：捕获自检期间日志，失败按 CardError/AssertionError 返回退出码，成功输出结果。"""
    global LOG_THRESHOLD
    saved_threshold = LOG_THRESHOLD
    SECRETS.reset()
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            selftest_checks()
    except CardError as exc:
        print(f"selftest failed [{exc.short}]: {exc.message}", file=sys.stderr)
        return exc.code
    except AssertionError as exc:
        print(f"selftest failed [E_VERIFY]: {exc}", file=sys.stderr)
        return EXIT_VERIFY
    finally:
        LOG_THRESHOLD = saved_threshold
        SECRETS.reset()
    emit_log("INFO", "selftest.ok", 0, "pure stdlib offline self-check passed")
    print("self-check ok")
    return EXIT_OK
```

条件：见卡头前提；`--selftest` 不读 `<CONFIG_FILE>`、不导入 `cryptography`、不创建套接字与磁盘文件；自检期间日志被重定向到内存，只有 `selftest.ok` 与 `self-check ok` 输出到真实 stderr/stdout。
检测/噪声：纯内存断言不产生网络连接与持久化文件；唯一外部可见行为是解释器进程启动与退出；若保存脚本到磁盘，Windows 可能产生文件创建事件。

### 16. 入口与统一异常兜底

本段实现 `main`：解析参数后分流；`--selftest` 直接运行自检；`--run`/`--mock` 读取配置、`--mock` 强制回环基址、设置日志阈值、记录不含 secret 的 `config.loaded`；`CardError` 按自带退出码与短码写 `fatal`，未预期异常归 `E_INTERNAL` 返回 2，Ctrl+C 返回 0。

以下为 `graph_mail_onedrive_poll.py` 第 16/16 段。

```python
# graph_mail_onedrive_poll.py 第 16/16 段：入口与统一异常兜底


def main(argv: list[str]) -> int:
    """程序入口：分流 selftest/run/mock，按 D02 返回 0–4；stdout 只输出正常摘要。"""
    global LOG_THRESHOLD
    try:
        cli = parse_args(argv[1:] if argv else [])
        if cli.get("help"):
            usage()
            return EXIT_OK
        if cli.get("mode") == "selftest":
            # 自检不读配置、不联网、不触盘；固定 INFO 阈值以输出 selftest.ok。
            LOG_THRESHOLD = LEVEL_NUM["INFO"]
            return run_selftest()
        json_cfg = load_config_file(cli, os.environ)
        cfg = build_config(cli, json_cfg, os.environ)
        if cfg.mode == "mock":
            # mock 的日志与运行配置统一显示实际回环基址，避免误以为会连外部租户。
            cfg = prepare_mock_config(cfg)
        LOG_THRESHOLD = LEVEL_NUM[cfg.log_level]
        unknown = sorted(set(json_cfg) - KNOWN_JSON_FIELDS)
        if unknown:
            # 未知字段只记数量，不打印键名或值，避免泄露误填内容。
            emit_log("WARN", "config.loaded", 1, f"ignored {len(unknown)} unknown config keys")
        auth_mode = ("cert_key" if cfg.cert_key_file else
                     ("client_secret" if cfg.allow_client_secret and cfg.client_secret else "mock_assertion"))
        # 只记录基址、邮箱、文件夹、轮询参数与认证方式类别，不写私钥路径或 secret。
        emit_log("INFO", "config.loaded", 0,
                 f"mode={cfg.mode} graph_base={cfg.graph_base} mailbox={cfg.mailbox} folder={cfg.folder} "
                 f"poll_interval={cfg.poll_interval} max_polls={cfg.max_polls} auth_mode={auth_mode}")
        if cfg.mode == "mock":
            return run_mock(cfg)
        return run_channel(cfg, UrllibTransport())
    except CardError as exc:
        # 受控错误：code 为 D02 退出码 0–4，err 写 short: message（emit_log 会脱敏）。
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc.message}")
        return exc.code
    except KeyboardInterrupt:
        # 启动/配置阶段中断按成功结束，不打印堆栈。
        emit_log("INFO", "poll.stop", 0, "interrupted")
        return EXIT_OK
    except Exception as exc:
        # 未预期异常按 E_INTERNAL(2) 兜底，只记录异常类名，避免异常消息夹杂路径或敏感值。
        emit_log("ERROR", "fatal", 2, "aborted: unexpected exception", err=f"E_INTERNAL: {type(exc).__name__}")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```

条件：见卡头前提；正常结束由 `run_selftest`、`run_mock` 或 `run_channel` 返回退出码；`--run` 缺证书且未显式允许 secret 时在配置校验阶段退出 1，不联网。
检测/噪声：入口不产生额外系统行为；`config.loaded` 只含基址、邮箱、文件夹、轮询参数与认证方式类别；`fatal` 行按退出码 1–4 标注 `rc` 与 `E_*`，不含令牌、断言、secret 或任务正文。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不联网 | 0 | `E_OK` |
| `--selftest` | 纯内存断言（配置、JWT、401/429、任务、URL、分片、状态、脱敏），不读写文件、不联网 | 0 | `E_OK`（`selftest.ok`） |
| `--mock` | 回环启动 mock，注入 401+429，两轮完成邮件 ping 回传与 OneDrive 去重下载/两片上传；约 1 秒退避 | 0 | `E_OK`（`mock.done`，stdout `mock ok: ...`） |
| `--run` 正常轮询 | 取令牌缓存 → 邮件 delta 翻页执行并 sendMail 回传 → OneDrive 列目录/eTag 去重/下载/上传 → 保存状态；达到 `--max-polls` 或 Ctrl+C 退出 | 0 | `E_OK`（`poll.tick`/`poll.done`/`poll.stop`） |
| 首次 delta 返回 401 | 强制刷新令牌一次并重放；第二次 401 退出 4 | 0 或 4 | `http.auth_refresh` / `E_AUTH`（`fatal`） |
| delta/sendMail/children/上传返回 429 | 读 `Retry-After` 休眠后重试最多 4 次；耗尽退出 2 | 2 | `E_RATE_LIMIT`（`http.rate_limited`） |
| Graph 403 / Exchange 策略拒绝 / 站点未授权 | 不重试，直接退出 4 | 4 | `E_PERM`（`fatal`） |
| Graph 404（邮箱、文件夹、站点或目录不存在） | 退出 1 | 1 | `E_NOT_FOUND`（`fatal`） |
| 缺少 `X-Task-Id` 或 `@removed` 项 | 跳过消息，继续后续项，不报错 | 0（本轮结束） | `mail.filtered`（DEBUG/INFO） |
| 非法 `X-Task-Id`、正文非 JSON、不支持命令或 echo 超长 | 记录 `mail.rejected` 并跳过该消息，不推进 `processed`、不阻塞后续消息 | 0（本轮结束） | `mail.rejected`（WARN） |
| OneDrive `eTag` 未变或 `tid` 已处理 | 不下载；仅列目录并更新/保持 `eTag` 记录 | 0（本轮结束） | `file.filtered`（DEBUG） |
| OneDrive 任务文件非法或 `tid` 与文件名不符 | 记录 `file.rejected`、写入 `eTag` 防反复重试，跳过该文件 | 0（本轮结束） | `file.rejected`（WARN） |
| 上传会话某分片失败/最后一片非 200/201 | 尽力 DELETE `uploadUrl` 取消会话，不更新 `eTag`/`processed`，下轮重试 | 传播 | `upload.cancel` 后 `fatal` |
| `/content` 302 指向非 HTTPS/回环或带 userinfo | 拒绝跟随，退出 3 | 3 | `E_VERIFY`（`fatal`） |
| `deltaLink`/`nextLink` 非同源、uploadUrl 非法 scheme | 不发送 Bearer/分片，退出 3 | 3 | `E_VERIFY`（`fatal`） |
| 令牌端点 401/403、JWT 字段不符、scope 不匹配 | 退出 4 或 3（mock/断言校验失败归 3） | 4 或 3 | `E_AUTH`/`E_PERM`/`E_VERIFY` |
| 配置 JSON 非法/BOM/重复键/超 1 MiB | 退出 3 | 3 | `E_JSON`/`E_VERIFY`（`fatal`） |
| 状态文件损坏或 schema 不符 | 不静默清零，退出 3 | 3 | `E_JSON`/`E_VERIFY`（`fatal`） |
| 显式 `--config` 不存在、占位符格式错误、误传 secret 命令行参数 | 在联网前退出 1 | 1 | `E_ARG`（`fatal`） |
| `--run` 无证书且未允许 secret、`cryptography` 缺失或私钥解析失败 | 不联网；参数/环境错误退出 1，库或私钥问题退出 3 | 1 或 3 | `E_ARG`/`E_VERIFY` |
| 状态文件或私钥无读权限、mock 端口被占用 | 退出 4 | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

本卡证据状态为 `文档核对`，未在真实测试租户或隔离靶场采集以下事件；字段名、事件名与阈值以测试租户审计配置、Graph 文档与 Microsoft Purview 审计实际导出为准，专属检测规则名与阈值**写卡时回填**。

- **Entra ID 登录日志（服务主体登录）。** 每次令牌获取对应服务主体 `client_credentials` 登录：关注 `appId`（`<CLIENT_ID>`）、`servicePrincipalId`、`tenantId`、`resourceDisplayName`（Microsoft Graph）、`authenticationProtocol`/`authenticationMethod`（客户端证书/断言，而非 password）、`ipAddress`、`userAgent`、`correlationId`、`status`。异常点：非预期来源 IP/UA、非工作时间高频刷新、同一应用突然从 secret 改用证书或多次 `invalid_client`（401）。证书断言对应的登录认证方式在导出字段中可能因日志 schema/版本不同而显现为 certificate/assertion 分类，以实际租户为准。
- **Entra 应用权限同意与注册变更。** `AuditLogs` 中应用注册/服务主体修改、`Add app role assignment to service principal`、管理员同意（`Consent to application`）、新增 `Mail.ReadWrite`/`Mail.Send`/`Sites.Selected` 以外的权限（尤其 `User.Read.All`、`Files.ReadWrite.All`）、新增证书凭据或 client secret、证书指纹变更。发现应用权限过宽或出现未知凭据时先吊销/移除再调查。`Sites.Selected` 的站点级权限变更（`POST /sites/<SITE_ID>/permissions` 或委托管理员操作）应核对只指向测试站点。
- **Exchange Online 邮箱审计。** 开启统一审计后邮箱审计记录可见 `MailItemsAccessed`（delta/读取邮件）、`Send`（`/sendMail` 回传，`ClientInfoString` 常含 Graph/服务主体信息，`UserPrincipalName` 可能为应用或邮箱、`OperationProperties` 含 `AppId`/客户端 IP）、`Update`/`Set-Mailbox` 类操作；管理审计（`Search-AdminAuditLog` / Purview 管理活动）可见 `New-ApplicationAccessPolicy`、`Set-ApplicationAccessPolicy`、`Remove-ApplicationAccessPolicy` 及策略作用域组变更。误报来源：合法后台集成、邮件归档/合规工具也会产生 `MailItemsAccessed`/`Send`，应结合应用 ID、策略范围与频率判断。
- **SharePoint/OneDrive 审计。** Microsoft Purview 审计中的 SharePoint/OneDrive 文件访问事件呈 `FileAccessed`、`FileDownloaded`、`FileUploaded`、`FileModified`（API 名称可能为 `FileAccessed`/`FileUploaded` 等，字段含 `SiteUrl`、`SourceRelativeUrl`、`SourceFileName`、`UserAgent`、`ClientIP`、`UserId`/`AppId`）；`/children` 轮询本身不产生文件访问事件但出现在 Graph 访问日志/受控代理中。异常点：仅访问测试站点却频繁列目录、写入 `outbox/`、单次大量分片 PUT、以及 `createUploadSession` 会话。误报来源：同步客户端（OneDrive sync）正常读写同名文件。
- **Graph 请求层与受控出口。** 受控反向代理/出口日志关注：对 `oauth2/v2.0/token` 的固定周期 POST、`/users/<MAILBOX>/mailFolders('<FOLDER>')/messages/delta` 与 `/sites/<SITE_ID>/drive/root:/<CHANNEL_DIR>:/children` 的高频周期请求、`/sendMail`、`/createUploadSession` 与带 `Content-Range` 的 PUT；401/403/404/429/5xx 计数与 429 `Retry-After` 间隔；TLS SNI/证书吊销检查。正常 Graph SDK 也会产生类似路径，需结合应用 ID、测试租户资源范围、轮询间隔（本卡默认 30 秒可调）与主机进程关联；不要把单次 401 重试误判为攻击。
- **主机与代码层。** 运行 `--run` 的主机可见 Python 进程、`CSKF_*` 环境变量注入方式（不要记录 secret 值）、读取私钥 PEM 的文件事件（Windows Sysmon 11 FileCreate 仅覆盖创建；读文件需 EDR/审计策略，Linux `auditd` 或 `open`/`openat` 审计）、访问 `<STATE_FILE>` 的读写与临时 `.graph-state-*.tmp` 创建/改名。排障日志为 JSON Lines，正常不含令牌；若出现私钥或 secret 明文应视为配置或日志脱敏缺陷。
- **ATT&CK 回填。** `T1102.002`（Web Service: Bidirectional Cloud Service；以 Graph 邮件/OneDrive 作为云端双向控制通道）与 `T1071.001`（Application Layer Protocol: Web Protocols；Graph HTTP/HTTPS 轮询），均属 Command and Control 战术；库内专属检测映射条目与规则名**写卡时回填**，可衔接 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 与 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 的读法（后者未针对 Graph 编写规则）。

## 清理与回滚

本卡编写阶段未改动任何租户或本机系统；以下步骤用于在一次性测试租户与隔离主机实际验证后的清理与复核。

- **删除本地产物与状态**：删除测试目录中的 `cskf.json`、`<STATE_FILE>`（含临时 `.graph-state-*.tmp`）、日志重定向文件、`__pycache__/` 与临时保存的 `graph_mail_onedrive_poll.py`（若仅作一次性运行）；清除当前会话环境变量 `CSKF_CERT_KEY_FILE`、`CSKF_CLIENT_SECRET`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL` 等（PowerShell `Remove-Item Env:CSKF_*`，Bash `unset`），并在新会话确认不存在。若通过命令行设置过占位符变量，也一并清除。
- **停止 mock/轮询进程**：`--mock` 结束会自动 `shutdown` 并关闭监听；确认本机无残留 Python 进程监听 `<LOCAL_PORT>`（`ss -lntp`/`netstat -ano | findstr :<LOCAL_PORT>`）。若 `--run` 在后台，先向该进程发送 Ctrl+C/中断并确认 `poll.stop` 写入状态后退出。
- **移除测试证书与凭据**：从测试密钥库/工作站删除临时客户端证书与私钥 PEM（Windows `certmgr.msc` 或 `Remove-Item Cert:\CurrentUser\My\<CERT_THUMBPRINT>`；Linux `rm` 测试 PEM 并确认权限），在 Entra 应用注册中删除对应证书凭据；若曾创建 client secret，删除并吊销（`Remove-MgApplicationPassword` 或门户），绝不把私钥/secret 提交入库。
- **撤销租户侧访问**：在 Exchange Online 删除测试策略 `Remove-ApplicationAccessPolicy -Identity "<策略标识>"`（先用 `Get-ApplicationAccessPolicy` 确认作用域只指向测试组），确认 `Test-ApplicationAccessPolicy` 对目标邮箱恢复正常拒绝/允许预期；删除只含 `<MAILBOX>` 的测试邮件组（如无其他用途）。在 SharePoint 测试站点删除为该应用创建的站点权限，撤销 `Sites.Selected` 授权；在 Entra 移除应用注册授予的 `Mail.ReadWrite`、`Mail.Send`、`Sites.Selected` 应用权限并删除测试 appRoleAssignment（或直接删除测试应用注册与服务主体，确认测试租户无残留）。
- **清理测试数据**：清空测试邮箱中的任务/回传邮件、删除 `<FOLDER>` 中测试邮件，清空 OneDrive 测试通道目录 `in/outbox/` 中 `task-*.json` 与 `result-*.json`（建议删除测试站点驱动器目录本身），恢复测试租户审计/告警配置与测试前一致。
- **复验**：本地无 `cskf.json`、状态文件、日志与 `__pycache__` 残留；`Get-ChildItem Env:CSKF_*` 为空；测试证书不在存储中；Entra 应用注册无多余权限/凭据；Exchange 策略已删除且 `Test-ApplicationAccessPolicy` 结果符合预期；测试站点无通道目录与应用权限；mock 端口未监听；快照恢复后主机与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines、退出码与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-115 需求行）。
- [TelegramBot轮询通道.md](TelegramBot轮询通道.md)（同类云轮询卡的结构、四层配置与脱敏写法）、[HTTP接触点服务.md](../caldera/HTTP接触点服务.md)（HTTP 接触点对照与观测写法）、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)（控制通道审计范围与停用约束，未针对 Graph 实测）、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)。
- [控制通道与远程任务 README](../../README.md)、[代码卡 README](../README.md)（本卡按写入约束只写目标文件，未改 README 与清单）。

### 官方文档、标准与 ATT&CK 核对（取得日期 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft identity platform：OAuth 2.0 client credentials flow | <https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-client-creds-grant-flow> | `client_credentials` 令牌端点、`/.default` 范围、`client_assertion` 表单字段与响应字段 |
| Microsoft identity platform：Application framework — certificate credentials / client assertion | <https://learn.microsoft.com/en-us/entra/identity-platform/certificate-credentials> | `client_assertion_type`、JWT 头 `x5t`、`aud`/`iss`/`sub`/`jti`/`nbf`/`exp` 与 RS256 签名要求 |
| Microsoft Graph：Delta query for messages | <https://learn.microsoft.com/en-us/graph/delta-query-messages> | `/users/{id}/mailFolders('{id}')/messages/delta`、`$select`、`@odata.nextLink`、`@odata.deltaLink` 与分页 |
| Microsoft Graph：message resource（internetMessageHeaders、bodyPreview、sendMail） | <https://learn.microsoft.com/en-us/graph/api/resources/message> ；<https://learn.microsoft.com/en-us/graph/api/user-sendmail> | `internetMessageHeaders` 结构、`bodyPreview` 长度说明、`POST /users/{id}/sendMail` 请求体与 202 响应 |
| Microsoft Graph：driveItem children 与上传会话 | <https://learn.microsoft.com/en-us/graph/api/driveitem-list-children> ；<https://learn.microsoft.com/en-us/graph/api/driveitem-createuploadsession> | `/drive/root:/{path}:/children`、`eTag`/`file`/`folder` facet、`createUploadSession` 与 `Content-Range` 分片、320 KiB 倍数约束 |
| Microsoft Graph：download content 与重定向 | <https://learn.microsoft.com/en-us/graph/api/driveitem-get-content> | `/content` 重定向到预签名 URL 的行为与不携带 Authorization 的要求 |
| Microsoft Graph：`Sites.Selected` 与站点权限 | <https://learn.microsoft.com/en-us/graph/permissions-reference> ；<https://learn.microsoft.com/en-us/graph/api/site-post-permissions> | `Sites.Selected` 仅为显式授权的站点/列表生效；`Mail.ReadWrite`/`Mail.Send` 应用权限说明 |
| Exchange：ApplicationAccessPolicy | <https://learn.microsoft.com/en-us/exchange/security-and-compliance/application-access-policy> ；<https://learn.microsoft.com/en-us/powershell/module/exchange/new-applicationaccesspolicy> | `New-ApplicationAccessPolicy`、`Test-ApplicationAccessPolicy`、`RestrictAccess` 与邮件组范围限制 |
| Microsoft Purview：审计日志保留与活动导出 | <https://learn.microsoft.com/en-us/purview/audit-log-activities> | `MailItemsAccessed`、`Send`、`FileAccessed`/`FileUploaded` 等活动名与审计字段 |
| RFC 7523（JWT Profile for OAuth 2.0 Client Authentication） | <https://www.rfc-editor.org/rfc/rfc7523> | JWT client assertion 语义与 `client_assertion_type` |
| RFC 4648（Base16/32/64） | <https://www.rfc-editor.org/rfc/rfc4648> | base64url 无填充编码（§5） |
| RFC 9110（HTTP Semantics） | <https://www.rfc-editor.org/rfc/rfc9110> | 401/403/404/429/202 状态语义与 `Retry-After` |
| MITRE ATT&CK T1102.002 | <https://attack.mitre.org/techniques/T1102/002/> | Web Service: Bidirectional Cloud Service |
| MITRE ATT&CK T1071.001 | <https://attack.mitre.org/techniques/T1071/001/> | Application Layer Protocol: Web Protocols |

### 许可

本卡文字与 Python 源码为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。文中引用的 Microsoft 产品、API、事件名、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；未复制 `msal` 或 Graph SDK 源码，`cryptography` 仅作为可选依赖提及而未被并入。示例中 `127.0.0.1`、`8080`、`lab.test`、全部 GUID、证书指纹、站点 ID、邮箱与任务 ID 均为回环或合成占位值，不含真实 C2 地址、租户、凭据、令牌或密钥。
取得日期：2026-12-23。

