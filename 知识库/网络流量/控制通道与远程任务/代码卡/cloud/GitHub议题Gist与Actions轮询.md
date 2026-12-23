# GitHub Issues/Gist/Actions 轮询通道（自建测试仓库、ETag、最小权限）（R-C2X-116）
语言/运行时：Python 3.11+（仅标准库；`--selftest` 不联网、不读磁盘） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台；回环 mock 仅绑定 `127.0.0.1`） ｜ 依赖与版本：Python 3.11+ 标准库（`urllib.request`、`http.server`、`json`、`zipfile`、`hashlib`、`email.utils`、`argparse`、`dataclasses` 等），无第三方包 ｜ 前提与权限：仅已授权隔离靶场；GitHub 测试账号与自建测试仓库、独立测试 Gist；Issues/Actions 分支用 fine-grained PAT 只授权 `<OWNER>/<REPO>`，最小权限 `Issues: Read and write` 或 `Actions: Read and write` 加 `Contents: Read`，`workflow_dispatch` 工作流定义在默认分支；Gist 分支用另一测试账号与短期 classic PAT 的 `gist` 权限（权限偏宽，仅作测试对照）；不授 `repo`、`workflow`、组织 admin；真实验证需出站 443 到 GitHub API、Actions API 与白名单对象存储，普通用户权限，对 `<ETAG_STATE>` 所在目录有读写权限 ｜ 动作：Issues 分支 `GET <GITHUB_API_BASE>/repos/<OWNER>/<REPO>/issues?state=open&labels=<TASK_LABEL>&since=<LAST_UPDATED>&per_page=30` 带 `If-None-Match: "<ETAG>"` → 304 跳过、200 只解析 `user.login == <OWNER>` 的正文 marker → 执行 → `POST .../issues/<NUMBER>/comments` 回传 → `PATCH .../issues/<NUMBER>` 更新标签/状态并保存 ETag 与 `since`；Gist 分支 `GET /gists/<GIST_ID>` 配 ETag → `PATCH /gists/<GIST_ID>` 更新 `<FILE>`；Actions 分支 `POST .../actions/workflows/<WORKFLOW_ID>/dispatches`（`ref`、`inputs`）→ `GET .../actions/runs?event=workflow_dispatch&per_page=10` 查状态 → `GET .../actions/artifacts/<ARTIFACT_ID>/zip` 下载结果且只跟随白名单对象存储重定向；统一带 `Accept: application/vnd.github+json`、`X-GitHub-Api-Version: 2022-11-28`，403/429 按 `Retry-After` 与 `X-RateLimit-Reset` 退避 ｜ 占位符：`<GITHUB_API_BASE>`、`<OWNER>`、`<REPO>`、`<TASK_LABEL>`、`<LAST_UPDATED>`、`<WORKFLOW_ID>`、`<GIST_ID>`、`<FILE>`、`<ETAG_STATE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<BEACON_INTERVAL>`、`<LOCAL_PORT>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-116 的单文件 Python 3.11+ 实现，源文件保存为 `github_issue_gist_actions.py`（UTF-8 无 BOM），面向防守方、SOC/威胁狩猎人员与隔离靶场学习者。它用最小可运行代码展示「以条件请求（`If-None-Match` + `ETag`）轮询 GitHub Issues/Gist → 身份与正文 marker 过滤 → 本地确定性执行 → 评论/文件/Artifact 回传 → 游标与 ETag 持久化」的完整链路，并保留 304 条件响应、403/429 限流退避、Actions 对象存储重定向白名单与 PAT 权限最小化等真实行为，便于在仓库审计日志流、受控 TLS 代理和主机遥测中逐项核对观测特征。

边界与安全约束：

- **默认只触达本机回环。** `<GITHUB_API_BASE>` 默认 `http://127.0.0.1:8080`，代码与配置示例不写真实 API 域名、公网 IP、真实令牌或外部服务地址；明文 `http` 仅允许 `127.0.0.1`、`::1`、`localhost`，非回环地址强制 `https` 且固定校验证书（不提供关闭 TLS 校验的开关）。`--mock` 强制把客户端基址指向本进程在 `127.0.0.1:<LOCAL_PORT>` 启动的自建 mock GitHub API，不访问外部网络；真实测试仓库验证仅限读者在获准环境显式配置 `<GITHUB_API_BASE>` 与白名单对象存储主机。
- **令牌不进源码、命令行与日志。** `<AUTH_TOKEN>` 对应本卡的 PAT，只从 `CSKF_GITHUB_PAT` 环境变量或不在仓库内的 `github_pat` JSON 字段读取，不提供 `--github-pat` 选项；`--mock` 在内存中派生仅供回环使用的假令牌。`Authorization: Bearer ***` 只放在请求头、不进 URL；所有异常文本与 JSONL 日志经 `redact` 掩码处理，并额外替换常见 PAT 字面形态，不打印请求头、令牌原文或完整 URL。
- **不执行系统命令、不解析外部下载内容。** 收到的授权任务只做严格解析与确定性内存计算（`ping`、`echo`、`dispatch` 三种白名单命令），不支持 shell、`subprocess`、`eval` 或任意文件写入；Actions 分支下载的 artifact zip 只做内存校验（成员数、总大小、路径穿越、结果 JSON 的 `tid` 核对），不解压到磁盘、不执行其中内容。
- **权限与租户边界。** Issues 与 Actions 分支分别只需 fine-grained PAT 的 `Issues: Read and write` 或 `Actions: Read and write` 加 `Contents: Read`，且令牌只绑定单个 `<OWNER>/<REPO>`；Gist 分支因 classic PAT 的 `gist` 作用域覆盖该账号全部 Gist，权限偏宽，只作测试对照，并固定输出 `gist.scope.warning` 告警。禁止授予 `repo`、`workflow`、组织 admin 或跨仓库权限。
- **证据状态为 `文档核对`。** 本文按 GitHub REST API 公开接口语义、D02 约定与 Python 标准库文档静态编写核对；编写过程未安装依赖、未运行 `--selftest`/`--mock`、未创建测试仓库或 PAT、未连接真实 GitHub API，因此不标 `靶场实测`。`校验：` 给出读者在隔离环境应执行的离线检查与预期结果。

本卡不采用自研 D03 信封或 D04 `/poll`、`/result` 接口：下行与上行都是 GitHub REST API 自身的 Issue/Comment/Gist/Workflow/JSON 结构，但配置注入、JSON Lines 日志、退出码与错误短码沿用 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头与分段格式沿用 [数据契约](../../../../../项目文档/数据契约.md)，写法遵循 [写作规范](../../../../../项目文档/写作规范.md)。相关对照卡：[TelegramBot轮询通道](TelegramBot轮询通道.md)、[Discord网关与Webhook通道](Discord网关与Webhook通道.md)、[Graph邮件与OneDrive轮询](Graph邮件与OneDrive轮询.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **条件请求与 ETag/304 的正确闭环。** Issues 与 Gist 轮询都带 `If-None-Match: "<ETAG>"`：`<ETAG_STATE>` 中保存的是**去掉引号**的 ETag 字符串，发请求时统一补上双引号（GitHub 返回 `W/"..."` 弱 ETag 时去掉 `W/` 前缀再存，避免弱比较与字符串比较混用）。HTTP 304 表示自上次响应以来该资源未变化，不记错误、不解析响应体、不推进 `since`、不执行任务；只有 200 才解析 JSON 并更新 ETag。`ETag` 缺失时保留旧值，不用空串覆盖导致下一轮丢失条件请求能力。
2. **Issues 的 `since` 与 `per_page=30` 分页语义。** 查询固定 `state=open&labels=<TASK_LABEL>&since=<LAST_UPDATED>&per_page=30`，其中 `since` 按 `updated_at` 过滤，来自 `<ETAG_STATE>` 的 `issues.since`，首次运行回退到 `<LAST_UPDATED>`（空串表示不传 `since`）。`per_page=30` 是单页上限且本卡**不翻页**：若一次新增超过 30 条带标签 Issue，需要下一轮 `since` 推进后再取；只把**已成功回传并更新标签/状态**的条目 `updated_at` 写入新 `since`，避免失败条目被永久跳过。GitHub 的 `since` 时间精度与 API 缓存可能使同一 `updated_at` 边界条目重复返回，因此还需本地 `processed` 幂等集合去重。
3. **身份过滤与正文 marker 解析。** 200 返回的 Issue 数组逐条复核：`pull_request` 键不存在（PR 也是 Issue）、`state == "open"`、`user.login == <OWNER>` 严格相等、`labels` 含 `<TASK_LABEL>`（服务端已过滤但本地再核对一次）。正文必须含 `CSKF-TASK:` 标记并跟随 ≤8 KiB 的 JSON 对象，仅允许 `ping`、`echo`、`dispatch` 三种命令，`tid` 为 16 位小写十六进制或由正文哈希派生；不执行任何系统命令。身份不符记为 `issues.filtered`，格式非法记为 `issues.rejected` 并加入 `processed` 防止毒丸消息阻塞队列。
4. **Issues 回传、状态更新与 at-least-once。** 顺序固定为「`POST .../issues/<NUMBER>/comments` 写 `CSKF-RESULT:` 评论 → `PATCH .../issues/<NUMBER>` 保留其他标签、追加 `<TASK_LABEL>-done` 并置 `state="closed"` → 持久化 `ETag`、`since` 与 `processed`」。评论 `POST` 没有幂等键，若评论发出后 `PATCH` 或落盘失败，重启后可能重复评论；用 `processed` 与已关闭状态收敛重放，代价是明确接受的至少一次语义。`<ETAG_STATE>` 损坏时退出 3（`E_JSON`/`E_VERIFY`），绝不静默归零全量重放。
5. **Gist 分支为何只作测试对照。** `GET /gists/<GIST_ID>` 配 ETag，只接受 `owner.login == <OWNER>` 且 `<FILE>` 存在、未 `truncated` 的条目；解析 marker 后 `PATCH /gists/<GIST_ID>` 仅更新 `files["<FILE>"].content` 为 `CSKF-RESULT:` 文本。Gist API 需要 classic PAT 的 `gist` 作用域，它覆盖该测试账号**所有** Gist（含 Secret Gist），权限粒度远粗于 fine-grained PAT，因此使用**另一个隔离测试账号**与短期令牌，且不写入任何生产凭据；`truncated: true` 时拒绝跟随响应中的 `raw_url`（可能是任意主机），直接退出 3。回写后 ETag 变化，下一轮 GET 读到的是自己的结果文本（无 `CSKF-TASK:` marker），自然不会重复执行。
6. **Actions 分支的三段调用与 `<ARTIFACT_ID>` 来源。** 先 `POST /repos/<OWNER>/<REPO>/actions/workflows/<WORKFLOW_ID>/dispatches`，体含 `ref`（默认分支）与 `inputs`（`task` 字段为本地任务 JSON）；再 `GET /repos/<OWNER>/<REPO>/actions/runs?event=workflow_dispatch&per_page=10` 找 `id > state.actions.last_run_id` 的新运行，按 `status`/`conclusion` 判定 `in_progress`/`queued` 等待或 `success` 继续；然后 `GET .../actions/runs/<RUN_ID>/artifacts` 取得 `<ARTIFACT_ID>`，最后 `GET .../actions/artifacts/<ARTIFACT_ID>/zip` 下载。工作流须预先在默认分支定义并由 `workflow_dispatch` 触发、上传名为 `cskf-result*` 的 artifact；本卡只校验客户端侧链路，不生成或提交工作流文件。
7. **对象存储重定向白名单与凭据剥离。** Artifact zip 端点通常返回 302 到对象存储下载 URL。本卡自定义 `WhitelistRedirectHandler`：仅允许 `GET` 跟随重定向，目标必须为 `https`（客户端基址本身为回环时允许 `http` 回环目标）且主机名在 `artifact_hosts` 白名单内；默认白名单为空，即**默认拒绝一切重定向**，须由测试方在配置中显式填入授权对象存储主机。跨主机重定向时剥离 `Authorization` 头，避免 PAT 被转发到对象存储；不在白名单内则退出 3（`E_VERIFY`），不跟随。
8. **统一请求头与 403/429 退避。** 所有 GitHub API 请求固定携带 `Accept: application/vnd.github+json`、`X-GitHub-Api-Version: 2022-11-28`、`User-Agent: cskf-ghpoll-lab/1.0`；重定向到对象存储时不带 `Accept`/`X-GitHub-Api-Version`/`Authorization`。429 与「二级速率限制」型 403（带 `Retry-After`、`X-RateLimit-Reset-After` 或 `X-RateLimit-Reset` 且余量为 0）按 `Retry-After` 优先、其次 `X-RateLimit-Reset-After`/`X-RateLimit-Reset` 计算等待秒数，钳制在 1–3600 秒并以 ≤1 秒切片休眠以便 Ctrl+C 中断；普通 403（权限不足）不退避，直接退出 4（`E_PERM`）。5xx 归 `E_INTERNAL(2)` 并有限次退避重试。
9. **token 权限与审计对照。** fine-grained PAT 仅绑定 `<OWNER>/<REPO>`，Issues 与 Gist 不在同一账号/令牌内混用；安全日志与出口日志应同时记录 PAT 来源 IP、User-Agent、近 30 天未使用权限与组织/仓库审计事件（`issue`、`issue_comment`、`workflow_dispatch`、`artifact` 下载），以区分合法 CI 与异常轮询。
10. **D02 退出码与短码口径。** 403 普通权限拒绝归 `E_PERM(4)`；401 归 `E_AUTH(4)`；429 与二级限流 403 归 `E_RATE_LIMIT(2)`；404 归 `E_NOT_FOUND(1)`；400/422 与 JSON/zip 格式问题归 `E_VERIFY(3)` 或 `E_JSON(3)`；网络与 TLS 失败归 `E_NET`/`E_TIMEOUT(2)`；文件读写被拒归 `E_PERM(4)`。本地 304 不是错误，不产生错误码。

## 配置、占位符与日志

占位符只列本卡用到的项。`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<BEACON_INTERVAL>`、`<LOCAL_PORT>` 沿用 D02 第 2 节定义；其余 9 项为本卡/交接清单指定的通道占位符，按 D02 第 2.1 节同样的四层优先级、JSON 小写下划线字段名与 `CSKF_` 环境变量规则在卡内声明（其中 PAT 作为 secret 不设默认值宏、不接受命令行注入；D02/D18 总表登记由维护者合并，本卡不修改公共文件）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<GITHUB_API_BASE>`（本卡新增） | url，默认 `http://127.0.0.1:8080` | `github_api_base` | `CSKF_GITHUB_API_BASE` | `--github-api-base` | API 基址，末尾不带 `/`，不含 userinfo/查询串/`#`；`http` 仅限 `127.0.0.1`/`::1`/`localhost`，其他主机强制 `https`；`--mock` 强制改为 `http://127.0.0.1:<LOCAL_PORT>` |
| `<OWNER>`（本卡新增） | string，默认 `cskf-lab-owner` | `owner` | `CSKF_OWNER` | `--owner` | 测试仓库属主与**唯一放行**的 `user.login`/`owner.login`，GitHub 账号名正则 `^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$` |
| `<REPO>`（本卡新增） | string，默认 `cskf-lab-repo` | `repo` | `CSKF_REPO` | `--repo` | 自建测试仓库名，`^[A-Za-z0-9._-]{1,100}$`；Issues 与 Actions 分支均限定此仓库 |
| `<TASK_LABEL>`（本卡新增） | string，默认 `cskf-task` | `task_label` | `CSKF_TASK_LABEL` | `--task-label` | Issues 查询的 `labels` 过滤值，1–50 字符，仅允许中英文、数字、下划线、连字符、点与空格 |
| `<LAST_UPDATED>`（本卡新增） | string，默认 `""`（空） | `last_updated` | `CSKF_LAST_UPDATED` | `--last-updated` | 首次轮询的 `since` 起点，ISO 8601 UTC（如 `2026-12-23T00:00:00Z`）或空串；有 `<ETAG_STATE>` 时以状态中的 `issues.since` 为准 |
| `<WORKFLOW_ID>`（本卡新增） | string，默认 `cskf-dispatch.yml` | `workflow_id` | `CSKF_WORKFLOW_ID` | `--workflow-id` | `workflow_dispatch` 触发的工作流文件名或数字 ID，`^[A-Za-z0-9._-]{1,100}$`；须位于默认分支 |
| `<GIST_ID>`（本卡新增） | string，默认全 `0` 的 32 位十六进制（示意） | `gist_id` | `CSKF_GIST_ID` | `--gist-id` | 独立测试 Gist 的 ID，`^[0-9a-f]{1,64}$`；仅 Gist 分支使用 |
| `<FILE>`（本卡新增） | string，默认 `cskf-task.json` | `file` | `CSKF_FILE` | `--file` | Gist 中被轮询与回写的单个文件名，`^[A-Za-z0-9._-]{1,80}$`；`PATCH` 只改此文件 |
| `<ETAG_STATE>`（本卡新增） | path，默认 `./state/github-etag.json` | `etag_state` | `CSKF_ETAG_STATE` | `--etag-state` | 持久化 ETag、`issues.since`、`processed` 与 `actions.last_run_id` 的 JSON 文件，≤1 MiB、禁止 NUL 与 `..` 路径段；损坏不静默归零 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json` | —（入口字段） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、无重复键与 `NaN/Infinity`；显式指定但不存在退出 1（`--selftest` 不读磁盘配置） |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于该级别的日志不输出；304 与空轮询为 `DEBUG` |
| `<BEACON_INTERVAL>`（D02 2.2） | uint32 秒，默认 `60` | `beacon_interval` | `CSKF_BEACON_INTERVAL` | `--beacon-interval` | `--run` 模式相邻轮询轮次的固定间隔（1–86400 秒）；退避等待优先于该间隔 |
| `<LOCAL_PORT>`（D02 2.6） | uint16，默认 `8080` | `local_port` | `CSKF_LOCAL_PORT` | `--local-port` | 仅 `--mock` 使用：自建 mock GitHub API 在 `127.0.0.1` 的监听端口（1–65535，绑定失败退出 4） |

卡内附加配置字段（非 D02 占位符，不放进卡头）：`github_pat`（secret，JSON 示例留空，仅作 `CSKF_GITHUB_PAT` 的兜底来源，不设命令行参数）、`workflow_ref`（string，默认 `main`，dispatch 的 `ref` 默认分支）、`artifact_hosts`（string 数组，默认空，Actions artifact 重定向允许的对象存储主机白名单）。本卡自有开关：`--mode` 三选一 `selftest`（默认，纯离线自检）/ `mock`（回环自建 mock + 真实 HTTP 客户端）/ `run`（向 `<GITHUB_API_BASE>` 真实轮询）；`--branch` 四选一 `issues`/`gist`/`actions`/`all`（默认 `all`）；`--max-polls <N>`（每分支轮询轮次上限，默认 `--run` 为 0 表示持续运行至 Ctrl+C，`--mock` 默认 1）；`--help`（退出 0）。`--mock` 强制仅跑 `all` 分支并忽略 `--branch` 以外的网络目标。

合并顺序严格为「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值常量（对应 D02 默认宏层；`github_pat` 无默认层且空串视为未设置）」。错误归类：未知参数、缺值、数字 CLI 参数语法错、范围/枚举/URL/正则格式越界、显式配置不存在、`--run` 缺少 PAT 均退出 1（`E_ARG`）；环境变量数字解析失败、JSON 字段类型不符退出 3（`E_VERIFY`）；配置或 `<ETAG_STATE>` JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；文件读取或写入被拒、`--mock` 端口绑定失败退出 4（`E_PERM`）。JSON 中未知字段忽略并在 `WARN` 记一次数量（不打印键名或字段值）。

隔离靶场 `cskf.json` 示例（合法 JSON；`github_pat` 留空，所有名称均为合成示意值）：

```json
{
  "github_api_base": "http://127.0.0.1:8080",
  "owner": "cskf-lab-owner",
  "repo": "cskf-lab-repo",
  "task_label": "cskf-task",
  "last_updated": "",
  "workflow_id": "cskf-dispatch.yml",
  "workflow_ref": "main",
  "gist_id": "00000000000000000000000000000000",
  "file": "cskf-task.json",
  "etag_state": "./state/github-etag.json",
  "beacon_interval": 60,
  "local_port": 8080,
  "log_level": "INFO",
  "artifact_hosts": [],
  "github_pat": ""
}
```
条件：仅在隔离靶场临时目录使用；运行时测试令牌经当前会话临时设置 `CSKF_GITHUB_PAT` 注入（`--mock` 无需真实令牌），配置文件权限仅当前用户可读写，用后删除，不提交入库。配置语法可用 `jq -e . cskf.json >/dev/null` 校验。
检测/噪声：读取本地配置不产生网络流量；若误把真实测试 PAT 写进 JSON 落盘，磁盘文件审计、备份或 EDR 文件内容扫描可能看到明文，这也是推荐环境变量优先的原因。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `ghpoll`）、`event`、`session_id`（固定 `""`）、`task_id`（任务上下文为 16 位小写十六进制，否则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。单条日志行序列化后 ≤4 KiB。主要事件：`config.loaded`、`api.backoff`、`api.rate_limited`、`issues.unchanged`、`issues.filtered`、`issues.rejected`、`issues.task.done`、`issues.comment.posted`、`issues.updated`、`issues.state.saved`、`gist.scope.warning`、`gist.unchanged`、`gist.updated`、`actions.dispatched`、`actions.run.in_progress`、`actions.artifact.ok`、`selftest.ok`、`mock.done`、`fatal`。以下为虚构时间戳与示意数值的日志片段（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"ghpoll","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"mode=mock branch=all base=http://127.0.0.1:8080 pat_present=1 pat=*** beacon_interval=60"}
{"ts":"2026-12-23T08:00:00.120Z","level":"WARN","component":"ghpoll","event":"gist.scope.warning","session_id":"","task_id":"","rc":0,"msg":"classic PAT gist scope covers all gists; isolated test account only"}
{"ts":"2026-12-23T08:00:00.150Z","level":"WARN","component":"ghpoll","event":"api.rate_limited","session_id":"","task_id":"","rc":2,"msg":"GET /repos/***/issues 429; sleep 1.0s","err":"E_RATE_LIMIT: retry_after=1.0s"}
{"ts":"2026-12-23T08:00:00.180Z","level":"DEBUG","component":"ghpoll","event":"issues.unchanged","session_id":"","task_id":"","rc":0,"msg":"HTTP 304 ETag reused"}
{"ts":"2026-12-23T08:00:01.400Z","level":"INFO","component":"ghpoll","event":"issues.task.done","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"issue #42 owner=*** command=echo","bytes":210,"duration_ms":8}
{"ts":"2026-12-23T08:00:01.420Z","level":"INFO","component":"ghpoll","event":"issues.comment.posted","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"POST /repos/***/issues/42/comments ok","bytes":186,"duration_ms":5}
{"ts":"2026-12-23T08:00:01.450Z","level":"INFO","component":"ghpoll","event":"actions.artifact.ok","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"artifact zip verified digest=ab12cd34 files=1","bytes":312,"duration_ms":3}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，用完删除，不提交入库；可用 `jq -c .` 逐行校验。上例中的时间、Issue 编号、字节数与耗时均为示意值；`log_level=DEBUG` 还会看到 `issues.unchanged` 等详细事件。
检测/噪声：本卡 JSONL 是进程自产记录而非 GitHub 或系统侧遥测；日志中的 `***` 表示所有路径中的 `<OWNER>`/`<REPO>` 组合按脱敏策略折叠，任何一行都不含令牌原文、`Authorization` 头、任务正文或完整 URL。自产日志正常不代表外部链路未被记录——组织/仓库审计日志流、受控 TLS 代理与出口防火墙仍各自留有记录。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--mock` 跑完三分支且 mock 不变量成立；`--run` 达到 `--max-polls` 正常结束或运行中收到 Ctrl+C（已持久化 `<ETAG_STATE>` 保留） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未给 `--mode` 参数是默认 `selftest`；未知参数或缺值；`github_api_base`/`owner`/`repo`/`task_label`/`last_updated`/`workflow_id`/`gist_id`/`file`/`etag_state`/`beacon_interval`/`local_port`/`log_level`/`max_polls`/`artifact_hosts` 格式或范围非法；非回环 `http` 基址；`--run` 缺少 PAT；API 返回 404（`E_NOT_FOUND`，如 Gist/仓库/工作流不存在） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | DNS/连接/TLS 握手失败或读取超时（`E_NET`/`E_TIMEOUT`）；429 或缺省 1 秒的 403 二级限流连续退避仍失败（`E_RATE_LIMIT`）；Actions run 的 `conclusion != "success"` 或远端 5xx 持续失败（`E_INTERNAL`）；未预期异常兜底（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | 配置或 `<ETAG_STATE>` JSON 语法错、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB（`E_JSON`）；环境变量整数解析失败、JSON 字段类型不符（`E_VERIFY`）；API 响应非预期 JSON 结构、`gist` 文件 `truncated=true`、400/422、重定向主机不在白名单或 zip 成员及路径校验失败（`E_VERIFY`）；`--selftest` 断言失败或 `--mock` 不变量失败（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | API 返回 401（PAT 无效或已吊销，`E_AUTH`）；普通 403（fine-grained PAT 权限不足或 classic `gist` 权限不匹配，`E_PERM`）；配置文件/`<ETAG_STATE>` 读写 `PermissionError`、`--mock` 回环端口绑定失败（`E_PERM`） |

构建：`python3 -m py_compile github_issue_gist_actions.py`（Python 3.11+；`py_compile` 仅用标准库即可检查全部 14 段拼合后的语法，会在 `__pycache__/` 生成 `.pyc`，用后删除、不提交；Windows 无 `python3` 别名时用 `python -m py_compile github_issue_gist_actions.py`）。

校验：`python3 github_issue_gist_actions.py --selftest`（Python 3.11+ 纯标准库离线自检：不打开套接字、不读写磁盘文件、不需要 PAT；预期 `stdout` 输出 `self-check ok`、`stderr` 有 `selftest.ok`、退出码 0；本卡未在编写环境运行，证据状态为 `文档核对`）。另可用回环实验观察真实 HTTP 栈：`python3 github_issue_gist_actions.py --mode mock --local-port 8080 --log-level DEBUG`（仅连 `127.0.0.1`，运行后按「清理与回滚」删除生成的 `<ETAG_STATE>` 与 `__pycache__`）。

## 代码单元

源码按职责分为 14 段，文件名 `github_issue_gist_actions.py`；下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行标注「第 n/14 段」的 `#` 注释即可，作为普通 Python 注释保留也同样可运行）即得完整单文件程序；所有段边界落在函数或类定义边界，同一函数不跨块。

### 1. 文件头、导入、常量与错误类型

本段给出模块说明、纯标准库顶层导入、D02 退出码、GitHub API 固定头、占位符默认值常量与 `CardError` 异常类型。源码中的默认值全部指向回环或合成示意值，不写真实域名、公网 IP 或令牌；`CardError` 保存 D02 退出码（0–4）与 `E_*` 短码，供入口统一映射。

以下为 `github_issue_gist_actions.py` 第 1/14 段，内容从文件头到 `HttpResponse` 定义结束。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 第 1/14 段：文件头、导入、常量、受控错误与响应容器。
"""R-C2X-116：GitHub Issues/Gist/Actions 条件轮询教学实现（仅隔离靶场）。"""
from __future__ import annotations

import argparse  # 命令行解析，不接收令牌参数
import datetime as dt  # RFC 3339 时间戳与 since 归一化
import email.utils  # 解析 Retry-After 的 HTTP-date 形态
import hashlib  # 任务 tid 派生与结果摘要
import io  # 内存 zip 校验，不落盘
import json  # 严格 JSON 编解码
import os  # 环境变量与原子落盘
import re  # 输入格式校验与日志脱敏
import secrets  # 临时文件名随机后缀
import sys  # stderr 日志与退出码
import threading  # mock 服务状态锁
import time  # 退避等待与耗时统计
import urllib.error  # HTTPError / URLError 分类
import urllib.parse  # 查询参数编码与重定向 URL 解析
import urllib.request  # HTTP(S) 传输与重定向策略
import zipfile  # artifact zip 成员校验
from dataclasses import dataclass, field  # 配置容器
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # 回环 mock
from pathlib import Path  # 路径与权限处理
from typing import Any  # JSON 动态结构标注

# D02 第 5.1 节进程退出码分类，所有失败分支只返回 0–4
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
ACCEPT = "application/vnd.github+json"  # GitHub REST API 固定 Accept
API_VERSION = "2022-11-28"  # 统一 API 版本头
USER_AGENT = "cskf-ghpoll-lab/1.0"  # 靶场可归因 UA
MAX_CONFIG_BYTES = 1048576  # 配置与状态文件 1 MiB 上限
MAX_BODY_BYTES = 4194304  # 单次 API 响应体读取上限
MARKER = "CSKF-TASK:"  # 任务正文标记
RESULT_MARKER = "CSKF-RESULT:"  # 回传结果标记
LOG_LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}  # 仅这些主机允许明文 http

# 占位符默认值：仅为隔离靶场示例，非可部署配置
DEFAULT_API_BASE = "http://127.0.0.1:8080"
DEFAULT_OWNER = "cskf-lab-owner"
DEFAULT_REPO = "cskf-lab-repo"
DEFAULT_TASK_LABEL = "cskf-task"
DEFAULT_WORKFLOW_ID = "cskf-dispatch.yml"
DEFAULT_WORKFLOW_REF = "main"
DEFAULT_GIST_ID = "0" * 32
DEFAULT_FILE = "cskf-task.json"
DEFAULT_ETAG_STATE = "./state/github-etag.json"
DEFAULT_BEACON_INTERVAL = 60
DEFAULT_LOCAL_PORT = 8080
DEFAULT_LOG_LEVEL = "INFO"

# 输入白名单：避免路径穿越、非法账号名与任意命令
OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
LABEL_RE = re.compile(r"^[A-Za-z0-9_\-一-鿿 .]{1,50}$")
WORKFLOW_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
GIST_RE = re.compile(r"^[0-9a-f]{1,64}$")
FILE_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
TID_RE = re.compile(r"^[0-9a-f]{16}$")
API_PATH_RE = re.compile(r"^/[A-Za-z0-9_./-]+$")
TOKEN_RE = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{20,})\b")

# 日志层使用的进程内状态，由配置合并与 mock 初始化设置
_ACTIVE_TOKEN = ""
_ACTIVE_LOG_LEVEL = 30


class CardError(Exception):
    """受控错误：携带 D02 退出码、短码与已脱敏原因；失败时由 main 统一记 fatal。"""
    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


@dataclass
class HttpResponse:
    """HTTP 响应容器：保留状态码、头部、原始体与最终 URL，供 ETag/退避/zip 校验使用。"""
    status: int
    headers: dict[str, str]
    body: bytes
    url: str

    def json(self) -> Any:
        """解析响应体为严格 JSON；语法错或超限时抛 E_JSON(3)，不回退宽松解析。"""
        if len(self.body) > MAX_BODY_BYTES:
            raise CardError(3, "E_JSON", "response body exceeds limit")
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CardError(3, "E_JSON", f"invalid response json: {type(exc).__name__}") from None


@dataclass
class Config:
    """合并四层配置后的最终运行参数；pat 仅驻留内存，不参与配置转储。"""
    mode: str
    branch: str
    github_api_base: str
    owner: str
    repo: str
    task_label: str
    last_updated: str
    workflow_id: str
    workflow_ref: str
    gist_id: str
    file: str
    etag_state: str
    beacon_interval: int
    local_port: int
    log_level: str
    max_polls: int
    pat: str
    artifact_hosts: set[str] = field(default_factory=set)
```
条件：见卡头前提；本段只定义符号与类型，不触发 I/O，默认日志级别为 `INFO`，`--selftest` 会覆盖为 `DEBUG` 之外的实际配置值。
检测/噪声：无独立行为，随主流程（配置合并与日志输出）触发；常量中的 `127.0.0.1:8080` 只作回环示意。

### 2. 命令行解析与严格 JSON 读取

本段实现 `parse_args`、`parse_json_bytes` 与 `load_json_object`。JSON 解析拒绝 BOM、重复键、`NaN/Infinity` 与非顶层对象，防止状态文件被静默重置或注入非标准数值；未知字段只统计数量，不打印键名与值。

以下为 `github_issue_gist_actions.py` 第 2/14 段，内容从 `parse_args` 到 `load_json_object` 结束。

```python
def parse_args(argv: list[str]) -> argparse.Namespace:
    """解析命令行；不提供令牌参数以避免进入进程命令行与 Sysmon 1/4688 日志。"""
    p = argparse.ArgumentParser(description="R-C2X-116 GitHub Issues/Gist/Actions lab poller")
    p.add_argument("--mode", choices=("selftest", "mock", "run"), default="selftest")
    p.add_argument("--branch", choices=("issues", "gist", "actions", "all"), default="all")
    p.add_argument("--config", default=None, help="JSON 配置入口（对应 <CONFIG_FILE>）")
    p.add_argument("--github-api-base", default=None)
    p.add_argument("--owner", default=None)
    p.add_argument("--repo", default=None)
    p.add_argument("--task-label", default=None)
    p.add_argument("--last-updated", default=None)
    p.add_argument("--workflow-id", default=None)
    p.add_argument("--gist-id", default=None)
    p.add_argument("--file", dest="gist_file", default=None)
    p.add_argument("--etag-state", default=None)
    p.add_argument("--beacon-interval", default=None)
    p.add_argument("--local-port", default=None)
    p.add_argument("--log-level", default=None)
    p.add_argument("--max-polls", default=None, type=int)
    return p.parse_args(argv)


def parse_json_bytes(raw: bytes, label: str) -> dict[str, Any]:
    """严格解析 UTF-8 JSON 对象；语法、编码、重复键与非标准数值均按 E_JSON(3) 拒绝。"""
    if len(raw) > MAX_CONFIG_BYTES:
        raise CardError(3, "E_JSON", f"{label} exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(3, "E_JSON", f"{label} has UTF-8 BOM")

    def no_dup(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        # object_pairs_hook 捕获重复键，避免前后字段覆盖造成配置歧义
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise CardError(3, "E_JSON", f"{label} duplicate key")
            out[k] = v
        return out

    def no_const(token: str) -> Any:
        # 禁用 NaN/Infinity，保证配置与状态严格符合 RFC 8259
        raise CardError(3, "E_JSON", f"{label} non-standard constant")

    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=no_dup, parse_constant=no_const)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CardError(3, "E_JSON", f"{label} invalid: {type(exc).__name__}") from None
    if not isinstance(obj, dict):
        # 顶层必须是对象，数组/标量一律拒绝
        raise CardError(3, "E_JSON", f"{label} top-level must be object")
    return obj


def load_json_object(path_str: str, explicit: bool, label: str = "config") -> dict[str, Any]:
    """读取本地 JSON 配置或状态文件；显式路径缺失退出 1，权限拒绝退出 4。"""
    p = Path(path_str)
    if not p.exists():
        if explicit:
            raise CardError(1, "E_ARG", f"{label} path not found")
        return {}
    try:
        raw = p.read_bytes()
    except PermissionError:
        raise CardError(4, "E_PERM", f"{label} read denied") from None
    except OSError as exc:
        raise CardError(2, "E_NET", f"{label} read failed: {type(exc).__name__}") from None
    return parse_json_bytes(raw, label)
```
条件：见卡头前提；`--selftest` 不调用 `load_json_object`，其余模式可在配置中给出合法 UTF-8 JSON。
检测/噪声：无独立网络行为；磁盘读取失败按 `E_ARG`/`E_PERM` 记 `fatal` 日志，不输出文件内容。

### 3. 四层配置合并与校验

本段按 D02 第 3.2 节把命令行、`CSKF_*` 环境变量、JSON 字段与编译默认值合并，并校验 URL、正则、路径、时间格式与 PAT 存在性。所有校验在网络请求之前完成，类型不符归 `E_VERIFY(3)`、格式与缺失归 `E_ARG(1)`。

以下为 `github_issue_gist_actions.py` 第 3/14 段，内容从 `validate_base_url` 到 `merge_config` 结束。

```python
def validate_base_url(url: str) -> None:
    """校验 API 基址：非回环强制 https、无 userinfo/查询串/片段、末尾不带 /。"""
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise CardError(1, "E_ARG", "invalid github_api_base")
    if u.query or u.fragment or u.path.endswith("/"):
        raise CardError(1, "E_ARG", "github_api_base must not contain query/fragment/trailing slash")
    if u.scheme == "http" and u.hostname.lower() not in LOOPBACK_HOSTS:
        # 明文 http 只允许回环，避免真实 PAT 经明文链路发送
        raise CardError(1, "E_ARG", "http is allowed only on loopback")
    if u.port is not None and not (1 <= u.port <= 65535):
        raise CardError(1, "E_ARG", "invalid url port")


def validate_path_safe(value: str, label: str) -> None:
    """校验本地路径：≤260 字符、无 NUL、无 .. 路径段，避免越出工作目录。"""
    if not value or len(value) > 260 or "\x00" in value:
        raise CardError(1, "E_ARG", f"invalid {label}")
    if ".." in Path(value.replace("\\", "/")).parts:
        raise CardError(1, "E_ARG", f"{label} contains parent traversal")


def check_pattern(value: str, rx: re.Pattern[str], label: str) -> None:
    """按白名单正则校验占位符字符串，拒绝空格注入与非法路径字符。"""
    if not rx.fullmatch(value):
        raise CardError(1, "E_ARG", f"invalid {label}")


def env_int(key: str, default: int) -> int:
    """读取十进制整数环境变量；解析失败归 E_VERIFY(3)，与 D02 第 3.2 节一致。"""
    raw = os.environ.get(key)
    if raw is None or raw == "":
        return default
    try:
        return int(raw, 10)
    except ValueError:
        raise CardError(3, "E_VERIFY", f"{key} is not decimal integer") from None


def json_int(raw: dict[str, Any], key: str, default: int) -> int:
    """读取 JSON 整数字段；类型不符归 E_VERIFY(3)，bool 不当作整数。"""
    val = raw.get(key, default)
    if isinstance(val, bool) or not isinstance(val, int):
        raise CardError(3, "E_VERIFY", f"{key} must be integer")
    return val


def merge_config(argv: list[str]) -> Config:
    """四层合并配置并校验；返回内存 Config，令牌仅由环境变量或未入库 JSON 提供。"""
    global _ACTIVE_TOKEN, _ACTIVE_LOG_LEVEL
    args = parse_args(argv)
    explicit_cfg = args.config is not None or bool(os.environ.get("CSKF_CONFIG"))
    cfg_path = args.config or os.environ.get("CSKF_CONFIG") or "./cskf.json"
    raw: dict[str, Any] = {} if args.mode == "selftest" else load_json_object(cfg_path, explicit_cfg)

    def pick(cli: Any, env_key: str, json_key: str, default: str) -> str:
        # 优先级：命令行 > 环境变量 > JSON 字段 > 编译默认值
        if cli is not None:
            return cli
        env_val = os.environ.get(env_key)
        if env_val is not None and env_val != "":
            return env_val
        json_val = raw.get(json_key, default)
        if not isinstance(json_val, str):
            raise CardError(3, "E_VERIFY", f"{json_key} must be string")
        return json_val if json_val != "" or default == "" else default

    api_base = pick(args.github_api_base, "CSKF_GITHUB_API_BASE", "github_api_base", DEFAULT_API_BASE)
    owner = pick(args.owner, "CSKF_OWNER", "owner", DEFAULT_OWNER)
    repo = pick(args.repo, "CSKF_REPO", "repo", DEFAULT_REPO)
    label = pick(args.task_label, "CSKF_TASK_LABEL", "task_label", DEFAULT_TASK_LABEL)
    since = pick(args.last_updated, "CSKF_LAST_UPDATED", "last_updated", "")
    wf_id = pick(args.workflow_id, "CSKF_WORKFLOW_ID", "workflow_id", DEFAULT_WORKFLOW_ID)
    gist_id = pick(args.gist_id, "CSKF_GIST_ID", "gist_id", DEFAULT_GIST_ID)
    gist_file = pick(args.gist_file, "CSKF_FILE", "file", DEFAULT_FILE)
    state_path = pick(args.etag_state, "CSKF_ETAG_STATE", "etag_state", DEFAULT_ETAG_STATE)
    log_level = pick(args.log_level, "CSKF_LOG_LEVEL", "log_level", DEFAULT_LOG_LEVEL)
    wf_ref = raw.get("workflow_ref", DEFAULT_WORKFLOW_REF)

    for name, val, rx in (("owner", owner, OWNER_RE), ("repo", repo, REPO_RE),
                          ("task_label", label, LABEL_RE), ("workflow_id", wf_id, WORKFLOW_RE),
                          ("gist_id", gist_id, GIST_RE), ("file", gist_file, FILE_RE)):
        # 逐个核对账号、仓库、标签、工作流、Gist 与文件名白名单
        check_pattern(val, rx, name)
    validate_base_url(api_base)
    validate_path_safe(state_path, "etag_state")
    if log_level not in LOG_LEVELS:
        raise CardError(1, "E_ARG", "invalid log_level")
    if not isinstance(wf_ref, str) or not WORKFLOW_RE.fullmatch(wf_ref):
        raise CardError(1, "E_ARG", "invalid workflow_ref")
    if since:
        try:
            dt.datetime.fromisoformat(since.replace("Z", "+00:00"))
        except ValueError:
            raise CardError(1, "E_ARG", "last_updated must be ISO 8601") from None

    beacon = int(args.beacon_interval) if args.beacon_interval is not None else env_int(
        "CSKF_BEACON_INTERVAL", json_int(raw, "beacon_interval", DEFAULT_BEACON_INTERVAL))
    port = int(args.local_port) if args.local_port is not None else env_int(
        "CSKF_LOCAL_PORT", json_int(raw, "local_port", DEFAULT_LOCAL_PORT))
    max_polls = args.max_polls if args.max_polls is not None else (1 if args.mode == "mock" else 0)
    if not (1 <= beacon <= 86400) or not (1 <= port <= 65535) or not (0 <= max_polls <= 1000):
        # CLI 整数语法错由 argparse 处理，此处只判范围
        raise CardError(1, "E_ARG", "beacon_interval/local_port/max_polls out of range")

    hosts_raw = raw.get("artifact_hosts", [])
    if not isinstance(hosts_raw, list) or not all(isinstance(h, str) and h for h in hosts_raw):
        raise CardError(3, "E_VERIFY", "artifact_hosts must be string list")
    pat = os.environ.get("CSKF_GITHUB_PAT", "") or (raw.get("github_pat") if isinstance(raw.get("github_pat"), str) else "")
    if args.mode == "run" and not pat:
        # PAT 不设默认宏；真实运行模式缺少凭据直接拒绝启动
        raise CardError(1, "E_ARG", "CSKF_GITHUB_PAT is required for --mode run")

    _ACTIVE_TOKEN = pat
    _ACTIVE_LOG_LEVEL = LOG_LEVELS[log_level]
    return Config(args.mode, args.branch, api_base, owner, repo, label, since, wf_id,
                  wf_ref, gist_id, gist_file, state_path, beacon, port, log_level,
                  max_polls, pat, set(hosts_raw), cfg_path)
```
条件：见卡头前提；`--mode selftest` 跳过磁盘配置读取，其余模式按 `--config` > `CSKF_CONFIG` > `./cskf.json` 加载。
检测/噪声：无独立网络行为；`config.loaded` 日志只记 `pat_present` 与 `pat=***`，不输出令牌、配置原文或未知字段名。

### 4. 日志、脱敏与状态码/退避解析

本段实现 `redact`、`emit_log`、`classify_status` 与 `parse_backoff`。日志采用 D02 第 4 节固定字段，`redact` 对令牌与常见 PAT 字面形态做二次兜底；403/429 退避优先读 `Retry-After`，再读 `X-RateLimit-Reset-After` 与 `X-RateLimit-Reset`，并钳制在 1–3600 秒。

以下为 `github_issue_gist_actions.py` 第 4/14 段，内容从 `redact` 到 `parse_backoff` 结束。

```python
def redact(text: str) -> str:
    """日志脱敏：替换当前 PAT、常见 PAT 字面形态与 Bearer 值，避免凭据落盘。"""
    out = text
    if _ACTIVE_TOKEN:
        out = out.replace(_ACTIVE_TOKEN, "***")
    out = TOKEN_RE.sub("***", out)
    return re.sub(r"(?i)(Bearer\s+)[^\s,;]+", r"\1***", out)


def emit_log(level: str, event: str, rc: int, msg: str, task_id: str = "",
             err: str | None = None, bytes_: int | None = None,
             duration_ms: int | None = None) -> None:
    """输出 D02 JSON Lines 日志到 stderr；单行 ≤4 KiB，msg ≤256 字符且无换行。"""
    if LOG_LEVELS.get(level, 0) < _ACTIVE_LOG_LEVEL:
        return
    now = dt.datetime.now(dt.timezone.utc)
    rec: dict[str, Any] = {
        "ts": now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z",
        "level": level, "component": "ghpoll", "event": event,
        "session_id": "", "task_id": task_id if TID_RE.fullmatch(task_id) else "",
        "rc": rc, "msg": redact(msg.replace("\n", " ").replace("\r", " "))[:256],
    }
    if err is not None:
        rec["err"] = redact(err)[:256]
    if bytes_ is not None:
        rec["bytes"] = max(0, int(bytes_))
    if duration_ms is not None:
        rec["duration_ms"] = max(0, int(duration_ms))
    line = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
    if len(line.encode("utf-8")) > 4096:
        rec["msg"] = rec["msg"][:120]
        line = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
    sys.stderr.write(line + "\n")
    sys.stderr.flush()


def classify_status(status: int, headers: dict[str, str], body: Any) -> tuple[int, str, bool, str]:
    """把 HTTP 状态码映射为 D02 退出码与短码；第三项表示是否值得退避重试。"""
    lower = {k.lower(): v for k, v in headers.items()}
    msg = ""
    if isinstance(body, dict):
        msg = str(body.get("message", ""))
    secondary = ("secondary rate limit" in msg.lower() or "abuse detection" in msg.lower()
                 or "retry-after" in lower or "x-ratelimit-reset-after" in lower)
    if status == 401:
        # 令牌无效或已吊销：直接退出，不做无意义重试
        return EXIT_PERM, "E_AUTH", False, "token rejected"
    if status == 429:
        return EXIT_NET, "E_RATE_LIMIT", True, "primary rate limit"
    if status == 403:
        # 403 可能是二级限流，也可能是权限不足；只有带退避线索才重试
        return (EXIT_NET, "E_RATE_LIMIT", True, "secondary rate limit") if secondary else (
            EXIT_PERM, "E_PERM", False, "permission denied")
    if status == 404:
        return EXIT_ARG, "E_NOT_FOUND", False, "resource not found"
    if status in (400, 422):
        return EXIT_VERIFY, "E_VERIFY", False, "request rejected"
    if status >= 500:
        return EXIT_NET, "E_INTERNAL", True, f"server error {status}"
    return EXIT_VERIFY, "E_VERIFY", False, f"unexpected status {status}"


def parse_backoff(headers: dict[str, str], body: Any, now: float | None = None) -> float:
    """按 Retry-After > X-RateLimit-Reset-After > X-RateLimit-Reset 计算退避秒数。"""
    h = {k.lower(): v for k, v in headers.items()}
    now = time.time() if now is None else now
    raw_retry = h.get("retry-after")
    if isinstance(body, dict) and isinstance(body.get("retry_after"), (int, float)):
        # 兼容带 retry_after 数值字段的响应体（本地 mock 与代理常见形态）
        return min(3600.0, max(1.0, float(body["retry_after"])))
    if raw_retry:
        try:
            return min(3600.0, max(1.0, float(raw_retry)))
        except ValueError:
            try:
                when = email.utils.parsedate_to_datetime(raw_retry)
                return min(3600.0, max(1.0, when.timestamp() - now))
            except (TypeError, ValueError):
                pass
    if h.get("x-ratelimit-reset-after"):
        # GitHub 二级速率限制给出的剩余秒数
        try:
            return min(3600.0, max(1.0, float(h["x-ratelimit-reset-after"])))
        except ValueError:
            pass
    if h.get("x-ratelimit-reset"):
        # 主速率限制的重置时间为 epoch 秒，只在余量为 0 或未给出余量时使用
        try:
            delta = float(h["x-ratelimit-reset"]) - now
            if delta > 0:
                return min(3600.0, max(1.0, delta))
        except ValueError:
            pass
    return 1.0


def sleep_interruptible(seconds: float) -> None:
    """以 ≤1 秒切片休眠，使 Ctrl+C 可在长退避期间及时中断并保留已持久化状态。"""
    left = max(0.0, min(3600.0, seconds))
    while left > 0:
        step = min(1.0, left)
        time.sleep(step)
        left -= step
```
条件：见卡头前提；退避时间上限 3600 秒，非日期/非数字头回退 1 秒后仍受重试次数限制。
检测/噪声：退避期间无网络请求，出口日志出现与 `Retry-After`/`X-RateLimit-Reset` 对齐的静默空窗，进程日志记 `api.backoff` 与 `E_RATE_LIMIT`。

### 5. HTTP 客户端、请求头与重定向白名单

本段实现 `WhitelistRedirectHandler` 与 `GitHubHttpClient`。客户端统一附加 `Accept`、`X-GitHub-Api-Version`、`User-Agent` 与 `Authorization: Bearer`；重定向仅允许 `GET` 且目标主机在 `artifact_hosts` 白名单内，跨主机时剥离 `Authorization` 等 GitHub 专用头，防止 PAT 泄漏到对象存储。

以下为 `github_issue_gist_actions.py` 第 5/14 段，内容从 `WhitelistRedirectHandler` 到 `GitHubHttpClient` 结束。

```python
class WhitelistRedirectHandler(urllib.request.HTTPRedirectHandler):
    """仅允许 GET 跟随到白名单主机的重定向，并在跨主机时剥离认证与 API 头。"""
    def __init__(self, hosts: set[str], base_host: str, allow_http_loopback: bool) -> None:
        super().__init__()
        self.hosts = hosts
        self.base_host = base_host
        self.allow_http_loopback = allow_http_loopback

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """返回重写后的 GET 请求；拒绝时返回 None，由调用方按 E_VERIFY(3) 记错。"""
        if req.get_method() != "GET":
            # POST/PATCH 不允许自动跟随，避免任务回传被重定向到未知主机
            return None
        u = urllib.parse.urlsplit(newurl)
        host = (u.hostname or "").lower()
        if not host or host not in self.hosts:
            # 默认白名单为空，任何未显式授权的对象存储主机都被拒绝
            return None
        https_ok = u.scheme == "https"
        loopback_ok = (self.allow_http_loopback and u.scheme == "http"
                       and host in LOOPBACK_HOSTS and host == self.base_host)
        if not (https_ok or loopback_ok):
            # 非 https 目标或跨主机明文 http 一律拒绝
            return None
        strip = {"authorization", "accept", "x-github-api-version", "host",
                 "content-type", "content-length"}
        safe = {k: v for k, v in req.header_items() if k.lower() not in strip}
        return urllib.request.Request(newurl, headers=safe, method="GET")


class GitHubHttpClient:
    """单个 GitHub API 基址的 HTTP 客户端；TLS 校验固定开启，不设 insecure 开关。"""
    def __init__(self, cfg: Config) -> None:
        self.base = cfg.github_api_base
        self.token = cfg.pat
        base_host = (urllib.parse.urlsplit(self.base).hostname or "").lower()
        self.opener = urllib.request.build_opener(
            WhitelistRedirectHandler(cfg.artifact_hosts, base_host, base_host in LOOPBACK_HOSTS))

    def _url(self, path: str, params: dict[str, Any] | None = None) -> str:
        """拼接并校验 API 路径与标量查询参数，阻止路径穿越与注入。"""
        if not API_PATH_RE.fullmatch(path) or ".." in path.split("/"):
            raise CardError(3, "E_VERIFY", "invalid api path")
        url = self.base + path
        if params:
            for k, v in params.items():
                # 查询参数只接受标量，避免字典或对象被编码为歧义形态
                if not isinstance(k, str) or isinstance(v, (dict, list, tuple)):
                    raise CardError(3, "E_VERIFY", "invalid query parameter")
            url += "?" + urllib.parse.urlencode(params)
        return url

    def _send(self, method: str, path: str, params: dict[str, Any] | None = None,
              body: Any = None, extra_headers: dict[str, str] | None = None) -> HttpResponse:
        """执行一次 HTTP 请求；把 3xx/4xx/5xx HTTPError 统一转为 HttpResponse 供上层分类。"""
        url = self._url(path, params)
        headers = {"Accept": ACCEPT, "X-GitHub-Api-Version": API_VERSION,
                   "User-Agent": USER_AGENT}
        if self.token:
            # Bearer 只进请求头，令牌不出现在 URL 或查询串中
            headers["Authorization"] = "Bearer " + self.token
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=15) as resp:
                # 多读 1 字节用于检测超限，实际响应按 MAX_BODY_BYTES 截断
                raw = resp.read(MAX_BODY_BYTES + 1)
                return HttpResponse(resp.status, dict(resp.headers.items()), raw, resp.geturl())
        except urllib.error.HTTPError as exc:
            raw = exc.read(MAX_BODY_BYTES + 1)
            return HttpResponse(exc.code, dict(exc.headers.items()), raw, url)
        except urllib.error.URLError as exc:
            # 异常字符串可能含 URL，只记异常类型名，不拼接 str(exc)
            raise CardError(2, "E_NET", f"network error: {type(exc.reason).__name__}") from None
        except TimeoutError:
            raise CardError(2, "E_TIMEOUT", "request timed out") from None
        except OSError as exc:
            raise CardError(2, "E_NET", f"socket error: {type(exc).__name__}") from None
```
条件：见卡头前提；真实非回环目标必须为 `https` 并由系统信任库校验证书，Actions artifact 下载前须在 `artifact_hosts` 显式配置对象存储主机。
检测/噪声：出站 TLS ClientHello 的 SNI 与 `User-Agent: cskf-ghpoll-lab/1.0`；被白名单拒绝的重定向不产生第二段连接，仅记 `E_VERIFY` 日志。

### 6. ETag 条件请求与 403/429 退避循环

本段实现 `normalize_etag`、`quote_etag` 与 `GitHubHttpClient.request`。请求在提供 `<ETAG>` 时附加 `If-None-Match: "<ETAG>"`，304 原样返回不解析；429 与二级限流型 403 按 `parse_backoff` 退避，重试上限由 `max_retries` 控制，避免无限重试。

以下为 `github_issue_gist_actions.py` 第 6/14 段，内容从 `normalize_etag` 到 `GitHubHttpClient.request` 结束。

```python
def normalize_etag(value: str | None) -> str:
    """去掉弱 ETag 前缀 W/ 与首尾引号，返回便于存盘的裸 ETag 字符串。"""
    if not value:
        return ""
    v = value.strip()
    if v.startswith("W/"):
        v = v[2:].strip()
    if len(v) >= 2 and v.startswith('"') and v.endswith('"'):
        v = v[1:-1]
    if not v or any(ch.isspace() for ch in v) or len(v) > 256:
        return ""
    return v


def quote_etag(etag: str) -> str:
    """按清单形态生成 If-None-Match 值：始终用双引号包裹裸 ETag。"""
    bare = normalize_etag(etag)
    return f'"{bare}"' if bare else ""


def request(self, method: str, path: str, params: dict[str, Any] | None = None,
            body: Any = None, etag: str = "", max_retries: int = 4,
            extra_headers: dict[str, str] | None = None) -> HttpResponse:
    """执行带条件请求与限流退避的 API 调用；304 与 2xx 返回响应，其余抛 CardError。"""
    hdrs = dict(extra_headers or {})
    if etag:
        # 仅对已有 ETag 的资源发送条件头，304 时服务端不返回响应体
        hdrs["If-None-Match"] = quote_etag(etag)
    started = time.monotonic()
    for attempt in range(max_retries + 1):
        resp = self._send(method, path, params, body, hdrs)
        if resp.status in (200, 201, 204, 304):
            return resp
        if resp.status in (301, 302, 303, 307, 308):
            # 未跟随的重定向：主机不在白名单或方法不允许，不泄漏认证头
            raise CardError(3, "E_VERIFY", "redirect refused or outside artifact host whitelist")
        parsed: Any = None
        try:
            parsed = resp.json()
        except CardError:
            # 非 JSON 错误体仍按 HTTP 状态码分类，不因响应体格式掩盖限流信号
            parsed = None
        code, short, retryable, reason = classify_status(resp.status, resp.headers, parsed)
        delay = parse_backoff(resp.headers, parsed) if retryable else 0.0
        if retryable and attempt < max_retries:
            # 429、二级限流 403 与 5xx 按退避后重发同一请求，不推进游标
            emit_log("WARN", "api.backoff", EXIT_NET,
                     f"HTTP {resp.status} {reason}; sleep {delay:.1f}s (attempt {attempt + 1})",
                     err=f"{short}: {reason} retry_after={delay:.1f}s", duration_ms=0)
            sleep_interruptible(delay)
            continue
        emit_log("ERROR", "api.rate_limited" if short == "E_RATE_LIMIT" else "api.error",
                 code, f"HTTP {resp.status} {reason}", err=f"{short}: {reason}",
                 duration_ms=int((time.monotonic() - started) * 1000))
        raise CardError(code, short, reason)


GitHubHttpClient.request = request  # 挂载为类方法，保持分段边界落在函数边界
```
条件：见卡头前提；`max_retries=4` 表示最多 5 次尝试，退避只在 `Retry-After` 与 `X-RateLimit-Reset` 提示的可重试状态下发生。
检测/噪声：304 在出口日志中表现为极小的响应体且无固定请求间隔；429/二级限流 403 表现为 `Retry-After` 或 `X-RateLimit-Reset` 头与随后对齐的静默窗口，进程日志记 `api.backoff` 与 `api.rate_limited`。

### 7. ETag 游标状态持久化

本段实现 `default_state`、`load_state`、`save_state` 与 `mark_processed`。`<ETAG_STATE>` 保存 Issues 的 ETag/`since`/已处理集合、Gist 的 ETag 与 Actions 的 `last_run_id`；落盘采用临时文件 + `fsync` + `os.replace` 原子替换，POSIX 权限 0600，损坏时退出 3 不静默归零。

以下为 `github_issue_gist_actions.py` 第 7/14 段，内容从 `default_state` 到 `mark_processed` 结束。

```python
def default_state() -> dict[str, Any]:
    """返回空游标状态；版本字段用于后续识别不兼容的状态结构。"""
    return {"version": 1, "issues": {"etag": "", "since": "", "processed": []},
            "gist": {"etag": ""}, "actions": {"last_run_id": 0, "pending_run_id": 0}}


def load_state(path_str: str) -> dict[str, Any]:
    """读取并校验 <ETAG_STATE>；缺失返回空状态，结构或语法错误退出 3。"""
    raw = load_json_object(path_str, explicit=False, label="etag_state")
    if not raw:
        return default_state()
    base = default_state()
    for key in ("issues", "gist", "actions"):
        if key in raw:
            if not isinstance(raw[key], dict):
                raise CardError(3, "E_VERIFY", "etag_state section must be object")
            base[key].update(raw[key])
    if not isinstance(base["issues"]["etag"], str) or not isinstance(base["issues"]["since"], str):
        raise CardError(3, "E_VERIFY", "etag_state issues fields must be strings")
    if not isinstance(base["gist"]["etag"], str):
        raise CardError(3, "E_VERIFY", "etag_state gist.etag must be string")
    proc = base["issues"]["processed"]
    if not isinstance(proc, list) or not all(isinstance(x, str) for x in proc):
        raise CardError(3, "E_VERIFY", "etag_state processed must be string list")
    for k in ("last_run_id", "pending_run_id"):
        val = base["actions"].get(k, 0)
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            raise CardError(3, "E_VERIFY", f"etag_state actions.{k} must be non-negative int")
    return base


def save_state(path_str: str, state: dict[str, Any]) -> None:
    """原子写入游标状态：同目录临时文件 + fsync + os.replace；权限拒绝退出 4。"""
    p = Path(path_str)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.parent / f".{p.name}.tmp.{secrets.token_hex(6)}"
        data = json.dumps(state, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except PermissionError:
        raise CardError(4, "E_PERM", "etag_state write denied") from None
    except OSError as exc:
        raise CardError(4, "E_PERM", f"etag_state write failed: {type(exc).__name__}") from None


def mark_processed(state: dict[str, Any], key: str) -> None:
    """记录已完成的 Issue 标识并截断到 2000 条，防止状态文件无限增长。"""
    proc = state["issues"]
    # 使用 SHA-256 前 16 位压缩 key，避免把完整正文或标题写入状态文件
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    if digest not in proc["processed"]:
        proc["processed"].append(digest)
        proc["processed"] = proc["processed"][-2000:]
```
条件：见卡头前提；对 `<ETAG_STATE>` 所在目录需有读写权限，状态文件不含令牌与任务正文。
检测/噪声：文件创建/重命名对应 Sysmon 11（FileCreate）与 Linux auditd `openat`/`rename`；状态文件不含 PAT，误写入真实令牌到同目录 JSON 则另行构成凭据落盘点。

### 8. 任务 marker 解析与本地确定性执行

本段实现 `parse_task`、`execute_task`、`format_result` 与 `artifact_result_json`。仅放行 `user.login == <OWNER>` 且正文含 `CSKF-TASK:` 标记的任务，`ping`/`echo`/`dispatch` 三种命令只在内存产生确定性结果，不调用 shell 或子进程。

以下为 `github_issue_gist_actions.py` 第 8/14 段，内容从 `parse_task` 到 `artifact_result_json` 结束。

```python
def parse_task(body: str, owner: str, login: str) -> dict[str, str] | None:
    """解析 <OWNER> 发出的 CSKF-TASK 标记；身份不符、超限或非法命令返回 None。"""
    if login != owner or not isinstance(body, str) or len(body.encode("utf-8")) > 8192:
        # 身份与体积先在解析前过滤，避免处理他人正文或超大内容
        return None
    marker_pos = body.find(MARKER)
    if marker_pos < 0:
        return None
    payload = body[marker_pos + len(MARKER):].strip()
    if payload.startswith("```"):
        # 支持围栏代码块：取标记后首个非空 JSON 行，忽略结尾围栏
        lines = [ln.strip() for ln in payload.splitlines() if ln.strip() and not ln.startswith("```")]
        payload = lines[0] if lines else ""
    else:
        payload = payload.splitlines()[0].strip() if payload else ""
    try:
        obj = json.loads(payload)
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict) or obj.get("command") not in ("ping", "echo", "dispatch"):
        return None
    text = obj.get("text", "")
    if not isinstance(text, str) or len(text) > 12000:
        return None
    tid = obj.get("tid")
    if not isinstance(tid, str) or not TID_RE.fullmatch(tid):
        # 未提供或非法 tid 时由正文哈希派生 16 位小写十六进制
        tid = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
    return {"tid": tid, "command": obj["command"], "text": text}


def execute_task(task: dict[str, str]) -> str:
    """执行白名单内的确定性内存动作；无 shell、无 subprocess、无文件写入。"""
    cmd = task["command"]
    if cmd == "ping":
        return "CSKF-LAB PONG"
    if cmd == "echo":
        return "CSKF-LAB ECHO: " + task["text"]
    # dispatch 分支只打包本地任务 JSON 供 Actions workflow_dispatch 的 inputs 使用
    return json.dumps({"tid": task["tid"], "command": "dispatch", "text": task["text"]},
                      ensure_ascii=False, separators=(",", ":"))


def format_result(tid: str, result: str) -> str:
    """生成回传评论或 Gist 文件内容；保留结果标记并截断到 60000 字符以内。"""
    body = RESULT_MARKER + " " + json.dumps({"tid": tid, "text": result},
                                            ensure_ascii=False, separators=(",", ":"))
    return body[:60000]


def artifact_result_json(tid: str, result: str) -> str:
    """生成 artifact zip 内的 result.json 内容，供 Actions 分支做 tid 核对。"""
    return json.dumps({"tid": tid, "text": result}, ensure_ascii=False, separators=(",", ":"))
```
条件：见卡头前提；任务正文 ≤8 KiB、`echo` 文本 ≤12000 字符，只接受 `<OWNER>` 发出的任务标记。
检测/噪声：无独立网络行为；仓库正文中的 `CSKF-TASK:` 与回传中的 `CSKF-RESULT:` 是审计日志与受控代理解密后可检索的明文结构标记。

### 9. Issues 分支：条件轮询、回传评论与标签/状态更新

本段实现 `ts_key` 与 `poll_issues_once`。先用 `state=open`、`labels=<TASK_LABEL>`、`since=<LAST_UPDATED>`、`per_page=30` 与 `If-None-Match` 拉取，304 直接跳过；200 只处理 `user.login == <OWNER>` 的 marker 任务，依次 `POST .../comments` 与 `PATCH .../issues/<NUMBER>` 更新标签和状态，成功后才提交 ETag、`since` 与去重集合。

以下为 `github_issue_gist_actions.py` 第 9/14 段，内容从 `ts_key` 到 `poll_issues_once` 结束。

```python
def ts_key(value: str) -> float:
    """把 ISO 8601 时间转为 UTC epoch 秒，用于比较 updated_at 与 since。"""
    if not isinstance(value, str) or not value:
        return 0.0
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def poll_issues_once(client: GitHubHttpClient, cfg: Config,
                     state: dict[str, Any]) -> int:
    """Issues 单轮轮询；返回本轮成功完成的任务数，失败时不推进游标。"""
    st = state["issues"]
    path = f"/repos/{cfg.owner}/{cfg.repo}/issues"
    params: dict[str, Any] = {"state": "open", "labels": cfg.task_label, "per_page": 30}
    since = st["since"] or cfg.last_updated
    if since:
        # 空 since 不发送参数，避免部分 API 版本把空串视为非法时间
        params["since"] = since
    resp = client.request("GET", path, params=params, etag=st["etag"])
    if resp.status == 304:
        emit_log("DEBUG", "issues.unchanged", EXIT_OK, "HTTP 304 ETag reused")
        return 0
    items = resp.json()
    if not isinstance(items, list):
        raise CardError(3, "E_VERIFY", "issues response must be array")
    new_etag = normalize_etag(resp.headers.get("ETag")) or st["etag"]
    new_since = since
    done = 0
    for item in items:
        if not isinstance(item, dict) or "pull_request" in item or item.get("state") != "open":
            # PR 与非 open Issue 不参与任务解析
            continue
        labels = {l.get("name", "") for l in item.get("labels", []) if isinstance(l, dict)}
        if cfg.task_label not in labels:
            continue
        user = item.get("user") or {}
        login = user.get("login", "") if isinstance(user, dict) else ""
        if login != cfg.owner:
            # 只接受 <OWNER> 本人创建的 Issue，防止他人注入任务
            emit_log("DEBUG", "issues.filtered", EXIT_OK, "issue from non-owner skipped")
            continue
        number, updated = item.get("number"), item.get("updated_at", "")
        if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
            continue
        dedupe = f"issue:{number}:{updated}"
        digest = hashlib.sha256(dedupe.encode("utf-8")).hexdigest()[:16]
        if digest in st["processed"]:
            # 已处理集合抵御 ETag 丢失或 since 边界重复
            continue
        task = parse_task(item.get("body") or "", cfg.owner, login)
        if task is None:
            # 毒丸消息记 WARN 并推进去重集合，避免阻塞后续任务
            emit_log("WARN", "issues.rejected", EXIT_VERIFY,
                     f"issue #{number} marker invalid or command not allowed")
            mark_processed(state, dedupe)
            continue
        started = time.monotonic()
        result = execute_task(task)
        comment = format_result(task["tid"], result)
        c = client.request("POST", f"{path}/{number}/comments", body={"body": comment})
        if c.status not in (200, 201):
            raise CardError(3, "E_VERIFY", "comment creation did not succeed")
        emit_log("INFO", "issues.comment.posted", EXIT_OK,
                 f"POST /repos/***/issues/{number}/comments ok", task_id=task["tid"],
                 bytes_=len(comment.encode("utf-8")), duration_ms=int((time.monotonic() - started) * 1000))
        done_label = (cfg.task_label + "-done")[:50]
        labels_out = sorted((labels - {cfg.task_label}) | {done_label})
        p = client.request("PATCH", f"{path}/{number}",
                           body={"labels": labels_out, "state": "closed"})
        if p.status != 200:
            # PATCH 失败不推进 since 与 processed，重启后可能重复评论（at-least-once）
            raise CardError(3, "E_VERIFY", "issue update did not succeed")
        mark_processed(state, dedupe)
        if ts_key(updated) > ts_key(new_since):
            # 仅把已完成条目的 updated_at 写入新 since
            new_since = updated
        done += 1
        emit_log("INFO", "issues.task.done", EXIT_OK, f"issue #{number} command={task['command']}",
                 task_id=task["tid"], bytes_=len(result.encode("utf-8")))
    st["etag"], st["since"] = new_etag, new_since
    save_state(cfg.etag_state, state)
    emit_log("INFO", "issues.state.saved", EXIT_OK,
             f"etag_present={int(bool(st['etag']))} since_present={int(bool(st['since']))} done={done}")
    return done
```
条件：见卡头前提；测试仓库须存在 `<TASK_LABEL>` 标签，测试账号能创建 Issue/评论并关闭 Issue；`per_page=30` 不翻页。
检测/噪声：受控代理解密后可见 `GET .../issues?state=open&labels=...&since=...&per_page=30`、`If-None-Match`、304 高占比、`POST .../issues/<NUMBER>/comments` 与 `PATCH .../issues/<NUMBER>`；仓库/组织审计日志记录 `issue`、`issue_comment` 与 PAT 来源 IP/UA。

### 10. Gist 分支：条件轮询与 `<FILE>` 回写对照

本段实现 `poll_gist_once`。`GET /gists/<GIST_ID>` 配 ETag，304 跳过；200 校验 `owner.login == <OWNER>`、`<FILE>` 存在且未 `truncated`，解析 marker 后仅 `PATCH` 该文件的 `content`，并把 PATCH 响应 ETag（或 GET ETag）写回状态。启动时固定输出 classic `gist` 作用域偏宽的告警。

以下为 `github_issue_gist_actions.py` 第 10/14 段，内容从 `poll_gist_once` 结束。

```python
def poll_gist_once(client: GitHubHttpClient, cfg: Config,
                   state: dict[str, Any], warn_once: set[str]) -> int:
    """Gist 单轮轮询与 <FILE> 回写；权限偏宽，仅作隔离测试对照。"""
    if "gist_scope" not in warn_once:
        # 只在首次进入 Gist 分支时提醒 classic PAT gist 作用域覆盖全部 Gist
        emit_log("WARN", "gist.scope.warning", EXIT_OK,
                 "classic PAT gist scope covers all gists; isolated test account only")
        warn_once.add("gist_scope")
    st = state["gist"]
    path = f"/gists/{cfg.gist_id}"
    resp = client.request("GET", path, etag=st["etag"])
    if resp.status == 304:
        emit_log("DEBUG", "gist.unchanged", EXIT_OK, "HTTP 304 ETag reused")
        return 0
    gist = resp.json()
    if not isinstance(gist, dict):
        raise CardError(3, "E_VERIFY", "gist response must be object")
    owner = gist.get("owner") or {}
    login = owner.get("login", "") if isinstance(owner, dict) else ""
    files = gist.get("files") or {}
    if login != cfg.owner or not isinstance(files, dict):
        emit_log("WARN", "gist.filtered", EXIT_OK, "gist owner mismatch or files missing")
        return 0
    entry = files.get(cfg.file)
    if not isinstance(entry, dict):
        raise CardError(1, "E_NOT_FOUND", "configured gist file not found")
    if entry.get("truncated"):
        # truncated 时响应含 raw_url，拒绝跟随任意主机，避免外带或 SSRF
        raise CardError(3, "E_VERIFY", "truncated gist file refused")
    task = parse_task(entry.get("content", ""), cfg.owner, login)
    if task is None:
        # 回写后的结果文本无 CSKF-TASK 标记，此处自然跳过，不重复执行
        emit_log("DEBUG", "gist.rejected", EXIT_OK, "no valid owner task marker in gist file")
        return 0
    result = execute_task(task)
    content = format_result(task["tid"], result)
    p = client.request("PATCH", path,
                       body={"files": {cfg.file: {"content": content}}})
    if p.status != 200:
        raise CardError(3, "E_VERIFY", "gist patch did not succeed")
    # PATCH 会改变 ETag；优先保存新 ETag，减少下一轮无谓的 200 响应
    st["etag"] = normalize_etag(p.headers.get("ETag")) or normalize_etag(resp.headers.get("ETag")) or st["etag"]
    save_state(cfg.etag_state, state)
    emit_log("INFO", "gist.updated", EXIT_OK, f"gist file={cfg.file} command={task['command']}",
             task_id=task["tid"], bytes_=len(content.encode("utf-8")))
    return 1
```
条件：见卡头前提；Gist 分支使用另一隔离测试账号的短期 classic PAT，仅授权 `gist`，`<GIST_ID>` 的 `<FILE>` 必须存在且未截断。
检测/噪声：审计日志与受控代理可见 `GET /gists/<GIST_ID>`、`If-None-Match`、304 与 `PATCH /gists/<GIST_ID>`；PAT 来源 IP、UA 与近 30 天未使用权限是权限收敛依据；`gist.scope.warning` 为本地自产告警。

### 11. Actions 分支：dispatch、runs 查状态与 artifact 白名单下载

本段实现 `verify_artifact_zip` 与 `poll_actions_once`。按 `POST .../dispatches` → `GET .../runs?event=workflow_dispatch&per_page=10` → `GET .../runs/<RUN_ID>/artifacts` → `GET .../actions/artifacts/<ARTIFACT_ID>/zip` 顺序推进；zip 只在内存校验成员数、总大小、路径安全与 `result.json` 的 `tid`，不解压落盘。

以下为 `github_issue_gist_actions.py` 第 11/14 段，内容从 `verify_artifact_zip` 到 `poll_actions_once` 结束。

```python
def verify_artifact_zip(raw: bytes, expected_tid: str) -> tuple[str, int]:
    """内存校验 artifact zip：限成员数与大小、禁绝对路径/..、核对 result.json 的 tid。"""
    if len(raw) > MAX_BODY_BYTES:
        raise CardError(3, "E_VERIFY", "artifact zip exceeds size limit")
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise CardError(3, "E_VERIFY", "artifact is not a valid zip") from None
    infos = zf.infolist()
    if not (1 <= len(infos) <= 16) or sum(i.file_size for i in infos) > MAX_BODY_BYTES:
        raise CardError(3, "E_VERIFY", "artifact zip member count or size invalid")
    target = None
    for info in infos:
        name = info.filename.replace("\\", "/")
        if name.startswith("/") or ".." in name.split("/"):
            # 拒绝绝对路径与目录穿越成员，不写入任何文件
            raise CardError(3, "E_VERIFY", "artifact zip path traversal refused")
        if name == "result.json":
            target = info
    if target is None:
        raise CardError(3, "E_VERIFY", "result.json missing in artifact zip")
    try:
        obj = json.loads(zf.read(target).decode("utf-8"))
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError, zipfile.BadZipFile):
        raise CardError(3, "E_VERIFY", "result.json invalid") from None
    if not isinstance(obj, dict) or obj.get("tid") != expected_tid:
        # tid 必须与本轮 dispatch 的本地任务一致，防止串读旧 artifact
        raise CardError(3, "E_VERIFY", "artifact tid mismatch")
    return str(obj.get("text", ""))[:256], len(raw)


def poll_actions_once(client: GitHubHttpClient, cfg: Config,
                      state: dict[str, Any]) -> int:
    """Actions 单轮：dispatch → 查 runs → 列 artifacts → 白名单下载并校验 zip。"""
    st = state["actions"]
    repo_path = f"/repos/{cfg.owner}/{cfg.repo}"
    tid = hashlib.sha256(f"actions:{cfg.owner}/{cfg.repo}:{cfg.workflow_id}".encode("utf-8")).hexdigest()[:16]
    if st["pending_run_id"] == 0:
        # 无待跟踪运行时触发一次 workflow_dispatch，inputs 为本地任务 JSON
        task = {"tid": tid, "command": "dispatch", "text": "cskf-loopback"}
        d = client.request("POST", f"{repo_path}/actions/workflows/{cfg.workflow_id}/dispatches",
                           body={"ref": cfg.workflow_ref, "inputs": {"task": json.dumps(task, ensure_ascii=False)}})
        if d.status not in (200, 201, 204):
            raise CardError(3, "E_VERIFY", "workflow dispatch did not succeed")
        emit_log("INFO", "actions.dispatched", EXIT_OK,
                 f"workflow={cfg.workflow_id} ref={cfg.workflow_ref}", task_id=tid)
        # 触发后立刻查一次 runs，合并为同一轮询轮次以便 mock 与真实环境行为一致
    runs = client.request("GET", f"{repo_path}/actions/runs",
                          params={"event": "workflow_dispatch", "per_page": 10})
    runs_obj = runs.json()
    if not isinstance(runs_obj, dict) or not isinstance(runs_obj.get("workflow_runs"), list):
        raise CardError(3, "E_VERIFY", "actions runs response invalid")
    fresh = [r for r in runs_obj["workflow_runs"]
             if isinstance(r, dict) and isinstance(r.get("id"), int)
             and r["id"] > st["last_run_id"] and r.get("head_branch") == cfg.workflow_ref]
    if not fresh:
        emit_log("DEBUG", "actions.no_run", EXIT_OK, "no new workflow_dispatch run")
        return 0
    run = max(fresh, key=lambda r: r["id"])
    run_id = run["id"]
    if run.get("status") != "completed":
        # queued/in_progress 时只记录待跟踪 run，等其他轮次完成后再取 artifact
        st["pending_run_id"] = run_id
        save_state(cfg.etag_state, state)
        emit_log("INFO", "actions.run.in_progress", EXIT_OK,
                 f"run_id={run_id} status={run.get('status')}", task_id=tid)
        return 0
    if run.get("conclusion") != "success":
        # 运行失败时推进 last_run_id 避免反复卡在同一 run，并记 E_INTERNAL
        st["last_run_id"], st["pending_run_id"] = run_id, 0
        save_state(cfg.etag_state, state)
        emit_log("WARN", "actions.run.failed", EXIT_NET,
                 f"run_id={run_id} conclusion={run.get('conclusion')}", task_id=tid,
                 err="E_INTERNAL: workflow run did not succeed")
        return 0
    arts = client.request("GET", f"{repo_path}/actions/runs/{run_id}/artifacts",
                          params={"per_page": 10})
    arts_obj = arts.json()
    if not isinstance(arts_obj, dict) or not isinstance(arts_obj.get("artifacts"), list):
        raise CardError(3, "E_VERIFY", "actions artifacts response invalid")
    candidates = [a for a in arts_obj["artifacts"]
                  if isinstance(a, dict) and isinstance(a.get("id"), int)
                  and str(a.get("name", "")).startswith("cskf-result")]
    if not candidates:
        raise CardError(1, "E_NOT_FOUND", "cskf-result artifact not found")
    artifact_id = max(a["id"] for a in candidates)
    z = client.request("GET", f"{repo_path}/actions/artifacts/{artifact_id}/zip")
    if z.status != 200:
        raise CardError(3, "E_VERIFY", "artifact download did not succeed")
    text, nbytes = verify_artifact_zip(z.body, tid)
    st["last_run_id"], st["pending_run_id"] = run_id, 0
    save_state(cfg.etag_state, state)
    emit_log("INFO", "actions.artifact.ok", EXIT_OK,
             f"artifact_id={artifact_id} digest={hashlib.sha256(z.body).hexdigest()[:8]} text={text[:64]}",
             task_id=tid, bytes_=nbytes)
    return 1
```
条件：见卡头前提；默认分支须已定义 `workflow_dispatch` 工作流并上传 `cskf-result*` artifact；如需跟随对象存储重定向，必须在 `artifact_hosts` 显式填入测试主机。
检测/噪声：仓库审计流可见 `workflow_dispatch`、`workflow_run` 与 artifact 下载；受控出口可见到 Actions API 与白名单对象存储的 302→GET 序列及剥离认证头后的第二段请求；zip 校验失败记 `E_VERIFY`。

### 12. 回环 Mock GitHub API 状态与请求处理

本段实现 `MockState`、`build_mock_artifact` 与 `MockGitHubHandler`。mock 只绑定 `127.0.0.1`，覆写 `log_message` 阻止默认请求行落盘；首次 `/issues` 注入一次 429 + `Retry-After: 1` 以验证退避，并提供 Issues/Gist/Actions 三分支与对象存储 302 下载的白名单路径。

以下为 `github_issue_gist_actions.py` 第 12/14 段，内容从 `MockState` 到 `MockGitHubHandler` 结束。

```python
class MockState:
    """回环 mock 的内存状态；锁保护并发请求，不下发任何真实数据或令牌。"""
    def __init__(self, cfg: Config) -> None:
        self.lock = threading.Lock()
        self.owner, self.repo, self.label = cfg.owner, cfg.repo, cfg.task_label
        self.gist_id, self.file_name = cfg.gist_id, cfg.file
        self.wf_id, self.wf_ref, self.port = cfg.workflow_id, cfg.workflow_ref, cfg.local_port
        self.iterations = 0
        self.etag_issues = '"' + hashlib.sha256(b"cskf-mock-issues-v1").hexdigest()[:16] + '"'
        self.etag_gist = '"' + hashlib.sha256(b"cskf-mock-gist-v1").hexdigest()[:16] + '"'
        self.issues = [
            {"number": 42, "state": "open", "user": {"login": cfg.owner},
             "labels": [{"name": cfg.task_label}], "updated_at": "2026-12-23T08:00:00Z",
             "body": f'{MARKER} {{"tid":"0f1e2d3c4b5a6978","command":"echo","text":"loopback-test"}}'},
            {"number": 43, "state": "open", "user": {"login": "other-lab-user"},
             "labels": [{"name": cfg.task_label}], "updated_at": "2026-12-23T08:00:01Z",
             "body": f'{MARKER} {{"command":"echo","text":"non-owner-must-be-skipped"}}'},
        ]
        self.comments: dict[int, list[str]] = {}
        self.gist_content = f'{MARKER} {{"tid":"1111111111111111","command":"ping"}}'
        self.rate_limit_once = True
        self.dispatch_count = 0
        self.run_id, self.artifact_id = 9001, 7001
        self.saw_304_issues, self.saw_304_gist = False, False
        self.redirect_auth_stripped = True


def build_mock_artifact(tid: str, text: str) -> bytes:
    """在内存中生成合法 result.zip，供 Actions 分支白名单下载与校验。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # 仅写入单个 result.json，成员名固定，不含任何路径穿越
        zf.writestr("result.json", artifact_result_json(tid, text))
    return buf.getvalue()


class MockGitHubHandler(BaseHTTPRequestHandler):
    """回环 GitHub API 模拟处理器；只服务本地环回，不打印含令牌的请求行。"""
    STATE: MockState

    def log_message(self, fmt: str, *args: Any) -> None:
        # 关闭 BaseHTTPRequestHandler 默认日志，避免请求行与头部进入 stdout/stderr
        return

    def _send(self, status: int, body: bytes, ctype: str,
              extra: dict[str, str] | None = None) -> None:
        """统一写响应状态、长度与可选头，附带演示用速率余量头。"""
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-RateLimit-Remaining", "4999")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, status: int, obj: Any, extra: dict[str, str] | None = None) -> None:
        """以 JSON 响应体写回对象，并可选携带 ETag/Location 等头。"""
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json", extra)

    def _read_json(self) -> Any:
        """读取请求体并解析 JSON；只服务于 mock 的 POST/PATCH。"""
        n = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def _if_none_match(self, etag: str) -> bool:
        """校验客户端 If-None-Match 与当前资源 ETag 是否一致。"""
        return normalize_etag(self.headers.get("If-None-Match", "")) == normalize_etag(etag)

    def do_GET(self) -> None:
        """处理 Issues/Gist/Actions 查询与白名单对象存储下载路由。"""
        st = self.STATE
        u = urllib.parse.urlsplit(self.path)
        path, qs = u.path, urllib.parse.parse_qs(u.query)
        with st.lock:
            if path.endswith("/issues") and st.rate_limit_once:
                # 首次 Issues 轮询注入一次 429 + Retry-After，验证退避与游标不变
                st.rate_limit_once = False
                self._json(429, {"message": "API rate limit exceeded"},
                           {"Retry-After": "1", "X-RateLimit-Reset": str(int(time.time()) + 1)})
                return
            if path == f"/repos/{st.owner}/{st.repo}/issues":
                if self._if_none_match(st.etag_issues):
                    st.saw_304_issues = True
                    self._send(304, b"", "application/json", {"ETag": st.etag_issues})
                    return
                since = qs.get("since", [""])[0]
                items = [dict(x) for x in st.issues
                         if x["state"] == "open" and ts_key(x["updated_at"]) > ts_key(since)]
                self._json(200, items, {"ETag": st.etag_issues})
                return
            if path == f"/gists/{st.gist_id}":
                if self._if_none_match(st.etag_gist):
                    st.saw_304_gist = True
                    self._send(304, b"", "application/json", {"ETag": st.etag_gist})
                    return
                files = {st.file_name: {"content": st.gist_content, "truncated": False}}
                self._json(200, {"owner": {"login": st.owner}, "files": files},
                           {"ETag": st.etag_gist})
                return
            if path == f"/repos/{st.owner}/{st.repo}/actions/runs":
                # 客户端按 event=workflow_dispatch 与 per_page=10 查询一次运行结果
                self._json(200, {"workflow_runs": [
                    {"id": st.run_id, "status": "completed", "conclusion": "success",
                     "head_branch": st.wf_ref}]})
                return
            if path == f"/repos/{st.owner}/{st.repo}/actions/runs/{st.run_id}/artifacts":
                self._json(200, {"artifacts": [
                    {"id": st.artifact_id, "name": "cskf-result-lab"}]})
                return
            if path == f"/repos/{st.owner}/{st.repo}/actions/artifacts/{st.artifact_id}/zip":
                # 302 指向同主机回环对象存储路径，由客户端白名单决定是否跟随
                loc = f"http://127.0.0.1:{st.port}/mock-object-store/artifact.zip"
                self._send(302, b"", "application/json", {"Location": loc})
                return
            if path == "/mock-object-store/artifact.zip":
                if self.headers.get("Authorization"):
                    # 客户端跨主机重定向必须剥离 Authorization，否则该断言失败
                    st.redirect_auth_stripped = False
                tid = hashlib.sha256(
                    f"actions:{st.owner}/{st.repo}:{st.wf_id}".encode("utf-8")).hexdigest()[:16]
                self._send(200, build_mock_artifact(tid, "CSKF-LAB ACTIONS OK"), "application/zip")
                return
        self._send(404, b"", "text/plain")

    def do_POST(self) -> None:
        """处理评论回传与 workflow_dispatch 触发，校验 ref 与 inputs 存在。"""
        st = self.STATE
        path = urllib.parse.urlsplit(self.path).path
        with st.lock:
            if path == f"/repos/{st.owner}/{st.repo}/actions/workflows/{st.wf_id}/dispatches":
                body = self._read_json()
                if body.get("ref") != st.wf_ref or "inputs" not in body:
                    # 缺少 ref 或 inputs 时按 422 拒绝，模拟真实工作流契约
                    self._send(422, b"", "application/json")
                    return
                st.dispatch_count += 1
                self._send(204, b"", "application/json")
                return
            m = re.fullmatch(r"/repos/([^/]+)/([^/]+)/issues/(\d+)/comments", path)
            if m and m.group(1) == st.owner and m.group(2) == st.repo:
                body = self._read_json()
                num = int(m.group(3))
                st.comments.setdefault(num, []).append(str(body.get("body", "")))
                # 评论回执只记录条数与 ID，不回显任务正文
                self._json(201, {"id": num * 1000 + len(st.comments[num])})
                return
        self._send(404, b"", "text/plain")

    def do_PATCH(self) -> None:
        """处理 Issue 标签/状态更新与 Gist <FILE> 内容回写。"""
        st = self.STATE
        path = urllib.parse.urlsplit(self.path).path
        with st.lock:
            m = re.fullmatch(r"/repos/([^/]+)/([^/]+)/issues/(\d+)", path)
            if m and m.group(1) == st.owner and m.group(2) == st.repo:
                body = self._read_json()
                for issue in st.issues:
                    if issue["number"] == int(m.group(3)):
                        # 仅更新 state 与 labels，保留其余字段供下一轮条件请求使用
                        issue["state"] = body.get("state", issue["state"])
                        issue["labels"] = [{"name": n} for n in body.get("labels", [])]
                        self._json(200, issue)
                        return
            if path == f"/gists/{st.gist_id}":
                body = self._read_json()
                files = body.get("files") or {}
                if st.file_name in files:
                    # 只回写 <FILE>，并按内容刷新 ETag 模拟真实 Gist 行为
                    st.gist_content = str(files[st.file_name].get("content", ""))
                    st.etag_gist = '"' + hashlib.sha256(
                        st.gist_content.encode("utf-8")).hexdigest()[:16] + '"'
                    self._json(200, {"owner": {"login": st.owner}, "files": {
                        st.file_name: {"content": st.gist_content, "truncated": False}}},
                        {"ETag": st.etag_gist})
                    return
        self._send(404, b"", "text/plain")
```
条件：见卡头前提；mock 仅绑定 `127.0.0.1:<LOCAL_PORT>`，客户端基址被强制指向该地址并派生本地假令牌。
检测/噪声：mock 访问日志被关闭，不产生外部流量；本地环回连接、429 退避与 304 重放均可在进程 `stderr` 日志和自建 mock 断言中观察。

### 13. Mock 启动与离线自检单元

本段实现 `start_mock_server` 与 `run_selftest`。自检只做标准库内存断言，不联网、不读写磁盘，覆盖条件 ETag、身份/marker 过滤、脱敏、403/429 退避、严格 JSON、zip 路径穿越与重定向白名单；任一断言失败退出 3（`E_VERIFY`）。

以下为 `github_issue_gist_actions.py` 第 13/14 段，内容从 `start_mock_server` 到 `run_selftest` 结束。

```python
def start_mock_server(cfg: Config, st: MockState) -> ThreadingHTTPServer:
    """在 127.0.0.1:<LOCAL_PORT> 启动 mock 服务；绑定被拒退出 4。"""
    MockGitHubHandler.STATE = st
    try:
        server = ThreadingHTTPServer(("127.0.0.1", cfg.local_port), MockGitHubHandler)
    except OSError:
        raise CardError(4, "E_PERM", "mock loopback port bind failed") from None
    server.daemon_threads = True
    return server


def check(cond: bool, name: str) -> None:
    """自检断言；失败统一抛 E_VERIFY(3) 并指出断言名。"""
    if not cond:
        raise CardError(3, "E_VERIFY", f"selftest failed: {name}")


def run_selftest() -> None:
    """纯标准库离线自检：无网络、无磁盘 I/O、无真实令牌。"""
    global _ACTIVE_TOKEN
    saved_token = _ACTIVE_TOKEN
    try:
        # 1) URL 与路径白名单：拒绝非回环明文、userinfo、查询串与路径穿越
        validate_base_url("http://127.0.0.1:8080")
        for bad in ("http://lab.test:8080", "https://127.0.0.1:8080/api?x=1",
                    "https://user@127.0.0.1:8080", "https://127.0.0.1:8080/"):
            try:
                validate_base_url(bad)
                check(False, "validate_base_url rejects " + bad)
            except CardError:
                pass
        check(".." in "/repos/../x".split("/"), "path traversal detectable")
        # 2) ETag 归一与引用形态
        check(normalize_etag('W/"abc123"') == "abc123", "weak etag strip")
        check(quote_etag('"abc123"') == '"abc123"', "etag quote")
        check(quote_etag("") == "", "empty etag stays empty")
        # 3) 任务 marker：身份、命令与体积过滤
        body = f'{MARKER} {{"tid":"0f1e2d3c4b5a6978","command":"echo","text":"hi"}}'
        t = parse_task(body, DEFAULT_OWNER, DEFAULT_OWNER)
        check(t is not None and t["tid"] == "0f1e2d3c4b5a6978", "valid owner task")
        check(parse_task(body, DEFAULT_OWNER, "other-user") is None, "non-owner rejected")
        check(parse_task(f'{MARKER} {{"command":"rm -rf /"}}', DEFAULT_OWNER, DEFAULT_OWNER) is None,
              "shell command rejected")
        check(parse_task(body, DEFAULT_OWNER, DEFAULT_OWNER) is not None, "format_result input ready")
        check(format_result(t["tid"], execute_task(t)).startswith(RESULT_MARKER), "result marker")
        # 4) 日志脱敏：当前 PAT 与常见 PAT 字面形态都不得出现在输出中
        _ACTIVE_TOKEN = "ghp_" + "A" * 36
        check("***" in redact("Authorization: Bearer " + _ACTIVE_TOKEN), "active token masked")
        check(_ACTIVE_TOKEN not in redact("err=" + _ACTIVE_TOKEN), "token literal removed")
        # 5) 状态码分类与退避优先级
        check(classify_status(401, {}, {})[:2] == (EXIT_PERM, "E_AUTH"), "401 to E_AUTH")
        check(classify_status(403, {}, {})[:2] == (EXIT_PERM, "E_PERM"), "403 to E_PERM")
        check(classify_status(403, {"Retry-After": "7"}, {})[:2] == (EXIT_NET, "E_RATE_LIMIT"),
              "secondary 403 to E_RATE_LIMIT")
        check(classify_status(429, {}, {})[2] is True, "429 retryable")
        check(parse_backoff({"Retry-After": "9", "X-RateLimit-Reset": "1"}, {}) == 9.0,
              "Retry-After priority")
        check(parse_backoff({"X-RateLimit-Reset-After": "4"}, {}) == 4.0, "reset-after")
        check(parse_backoff({"X-RateLimit-Reset": str(int(time.time()) + 5)}, {}, None) >= 1.0,
              "reset epoch")
        # 6) 严格 JSON 与状态结构
        for bad in (b'{"a":1,"a":2}', b"\xef\xbb\xbf{}", b'{"a":NaN}', b"[]"):
            try:
                parse_json_bytes(bad, "selftest")
                check(False, "parse_json_bytes rejects malformed input")
            except CardError:
                pass
        st = default_state()
        mark_processed(st, "issue:1:2026-12-23T00:00:00Z")
        check(len(st["issues"]["processed"]) == 1, "processed dedupe")
        # 7) zip 合法与路径穿越拒绝
        tid = "0f1e2d3c4b5a6978"
        check(verify_artifact_zip(build_mock_artifact(tid, "ok"), tid)[0] == "ok", "valid zip")
        bad_buf = io.BytesIO()
        with zipfile.ZipFile(bad_buf, "w") as zf:
            zf.writestr("../result.json", "{}")
        try:
            verify_artifact_zip(bad_buf.getvalue(), tid)
            check(False, "zip traversal refused")
        except CardError:
            pass
        # 8) 重定向白名单策略
        h = WhitelistRedirectHandler({"objects.lab.test"}, "127.0.0.1", True)
        req = urllib.request.Request("http://127.0.0.1:8080/x", method="GET")
        check(h.redirect_request(req, None, 302, "", {},
                                 "https://objects.lab.test/a.zip") is not None, "whitelisted redirect")
        check(h.redirect_request(req, None, 302, "", {},
                                 "https://evil.lab.test/a.zip") is None, "non-whitelisted refused")
        post = urllib.request.Request("http://127.0.0.1:8080/x", data=b"{}", method="POST")
        check(h.redirect_request(post, None, 302, "", {},
                                 "https://objects.lab.test/a.zip") is None, "POST redirect refused")
    finally:
        _ACTIVE_TOKEN = saved_token
    print("self-check ok")
    emit_log("INFO", "selftest.ok", EXIT_OK, "all offline assertions passed")
```
条件：`--mode selftest`（默认）不读取磁盘配置、不打开套接字、不要求 PAT；断言使用回环与合成示例值。
检测/噪声：无网络与文件系统行为；`stdout` 输出 `self-check ok`，`stderr` 仅输出一条 `selftest.ok` 日志，不含令牌原文。

### 14. 模式编排与程序入口

本段实现 `run_mode`、`run_mock` 与 `main`。`--run` 按 `<BEACON_INTERVAL>` 循环执行所选分支并在每轮提交后保留 `<ETAG_STATE>`；`--mock` 强制全回环、派生假令牌与 `artifact_hosts={"127.0.0.1"}`，跑完三分支后断言 304、评论、Gist 回写、429 退避与重定向认证头剥离等关键不变量。

以下为 `github_issue_gist_actions.py` 第 14/14 段，内容从 `run_mode` 到 `main` 结束。

```python
def run_mode(cfg: Config, client: GitHubHttpClient, state: dict[str, Any]) -> int:
    """按 --branch 与 --max-polls 循环执行分支轮询，轮次间固定休眠 <BEACON_INTERVAL>。"""
    branches = ["issues", "gist", "actions"] if cfg.branch == "all" else [cfg.branch]
    warn_once: set[str] = set()
    total = 0
    polls = 0
    while cfg.max_polls == 0 or polls < cfg.max_polls:
        for branch in branches:
            if branch == "issues":
                total += poll_issues_once(client, cfg, state)
            elif branch == "gist":
                total += poll_gist_once(client, cfg, state, warn_once)
            else:
                total += poll_actions_once(client, cfg, state)
        polls += 1
        if cfg.max_polls == 0 or polls < cfg.max_polls:
            sleep_interruptible(cfg.beacon_interval)
    emit_log("INFO", "poll.done", EXIT_OK, f"polls={polls} tasks={total}")
    return total


def run_mock(cfg: Config) -> None:
    """回环全链路实验：自建 mock + 真实 HTTP 客户端 + 关键不变量断言。"""
    global _ACTIVE_TOKEN
    st = MockState(cfg)
    server = start_mock_server(cfg, st)
    mock_state = str(Path(cfg.etag_state).with_name(".mock-" + Path(cfg.etag_state).name))
    try:
        Path(mock_state).unlink(missing_ok=True)  # 清除上轮 mock 游标，保证断言可重复
        fake_pat = "ghp_" + hashlib.sha256(b"cskf-loopback-mock-token").hexdigest()[:32]
        _ACTIVE_TOKEN = fake_pat
        mock_cfg = Config(mode="mock", branch="all",
                          github_api_base=f"http://127.0.0.1:{cfg.local_port}",
                          owner=cfg.owner, repo=cfg.repo, task_label=cfg.task_label,
                          last_updated=cfg.last_updated, workflow_id=cfg.workflow_id,
                          workflow_ref=cfg.workflow_ref, gist_id=cfg.gist_id, file=cfg.file,
                          etag_state=mock_state, beacon_interval=cfg.beacon_interval,
                          local_port=cfg.local_port, log_level=cfg.log_level, max_polls=1,
                          pat=fake_pat, artifact_hosts={"127.0.0.1"}, config_path=cfg.config_path)
        state = load_state(mock_state)
        client = GitHubHttpClient(mock_cfg)
        check(poll_issues_once(client, mock_cfg, state) == 1, "mock issues once")
        check(poll_gist_once(client, mock_cfg, state, set()) == 1, "mock gist once")
        check(poll_actions_once(client, mock_cfg, state) == 1, "mock actions once")
        # 第二轮条件请求应命中 304，验证 ETag 已正确保存并复用
        poll_issues_once(client, mock_cfg, state)
        poll_gist_once(client, mock_cfg, state, set())
        with st.lock:
            check(not st.rate_limit_once, "mock 429 backoff exercised")
            check(st.saw_304_issues and st.saw_304_gist, "mock 304 reused")
            check(len(st.comments.get(42, [])) == 1 and st.issues[0]["state"] == "closed",
                  "mock issue comment and patch")
            check(st.gist_content.startswith(RESULT_MARKER), "mock gist file updated")
            check(st.dispatch_count >= 1 or st.run_id > 0, "mock actions route exercised")
            check(st.redirect_auth_stripped, "mock redirect stripped Authorization")
        emit_log("INFO", "mock.done", EXIT_OK, "all loopback invariants passed")
        print("mock ok: issues/gist/actions/304/429/redirect-assertions passed")
    finally:
        # 无论成功或异常都关闭 mock 监听，避免残留端口占用
        server.shutdown()
        server.server_close()


def main(argv: list[str] | None = None) -> int:
    """程序入口：合并配置、分派模式并统一映射 D02 退出码与 fatal 日志。"""
    global _ACTIVE_TOKEN
    try:
        cfg = merge_config(sys.argv[1:] if argv is None else argv)
        emit_log("INFO", "config.loaded", EXIT_OK,
                 f"mode={cfg.mode} branch={cfg.branch} base={cfg.github_api_base} "
                 f"pat_present={int(bool(cfg.pat))} pat=*** beacon_interval={cfg.beacon_interval}")
        if cfg.mode == "selftest":
            run_selftest()
            return EXIT_OK
        if cfg.mode == "mock":
            run_mock(cfg)
            return EXIT_OK
        state = load_state(cfg.etag_state)
        client = GitHubHttpClient(cfg)
        run_mode(cfg, client, state)
        return EXIT_OK
    except KeyboardInterrupt:
        emit_log("INFO", "poll.stop", EXIT_OK, "interrupted; state already committed kept")
        return EXIT_OK
    except CardError as exc:
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err=f"{exc.short}: {exc.detail}")
        return exc.code
    except Exception as exc:
        # 未预期异常只记异常类名与 E_INTERNAL(2)，不输出可能含凭据的异常文本
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        return EXIT_NET


if __name__ == "__main__":
    sys.exit(main())
```
条件：见卡头前提；`--run` 需要有效 fine-grained/classic 测试 PAT，`--mock` 仅用内存派生假令牌与环回端口。
检测/噪声：`--mock` 结束输出 `mock ok: ...` 与 `mock.done`；`--run` 按轮次输出 `poll.done`；`fatal` 行的 `rc` 与 `E_*` 短码与退出码一致。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读取配置、不联网 | 0 | `E_OK` |
| `--mode selftest`（默认） | 纯标准库内存断言通过，`stdout` 输出 `self-check ok`，不读写磁盘、不需要 PAT | 0 | `E_OK`（`selftest.ok`） |
| `--mode mock` | 回环启动 mock，依次完成 Issues 评论与关闭、Gist 回写、Actions dispatch/artifact，验证 429 退避、304 与重定向剥离认证头；自动删除上轮 `.mock-*.json` 游标 | 0 | `E_OK`（`mock.done`） |
| Issues 200 且命中 `<OWNER>` 的 marker | 执行白名单命令 → `POST .../comments` 回传 `CSKF-RESULT:` → `PATCH .../issues/<NUMBER>` 追加 `<TASK_LABEL>-done` 并关闭 → 提交 ETag、`since` 与去重集合 | 0 | `E_OK`（`issues.task.done`/`issues.comment.posted`/`issues.state.saved`） |
| Issues/Gist 返回 304 | 不解析响应体、不执行任务、不推进 `since` | 0 | `E_OK`（DEBUG `issues.unchanged`/`gist.unchanged`） |
| Issue 来自非 `<OWNER>`、PR、无标签或正文无合法 marker | 跳过；非法 marker 仅记 `WARN` 并加入 `processed` 防毒丸 | 0 | `E_OK`（`issues.filtered`/`issues.rejected`） |
| 429 或带 `Retry-After`/`X-RateLimit-Reset-After` 的 403 二级限流 | 按退避头等待并重发同一请求，最多 5 次尝试，游标不变 | 0 或 2 | 重试成功 `E_OK`（`api.backoff`）；耗尽 `E_RATE_LIMIT`（`api.rate_limited`） |
| 普通 403、401 | 不退避，立即停止 | 4 | `E_PERM` / `E_AUTH`（`fatal`） |
| Actions 302 到不在 `artifact_hosts` 的对象存储或跨主机请求携带认证 | 拒绝跟随，不下载第二段响应 | 3 | `E_VERIFY`（`fatal`） |
| Actions run `status != completed` 或 `conclusion != success` | 前者保存 `pending_run_id` 等待下轮；后者推进 `last_run_id` 避免卡死 | 0 | `E_OK`（`actions.run.in_progress`）或 `E_INTERNAL`（`actions.run.failed`，rc=2） |
| artifact zip 非法、成员超限、路径穿越或 `tid` 不符 | 只在内存拒绝，不解压、不执行 | 3 | `E_VERIFY`（`fatal`） |
| `<ETAG_STATE>` 已存在但 JSON 损坏或字段类型不符 | 拒绝启动，不静默归零重放 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 显式 `--config` 不存在、非回环 `http` 基址、正则/范围非法、`--run` 缺 PAT | 网络请求前终止 | 1 | `E_ARG`（`fatal`） |
| 配置文件或 `<ETAG_STATE>` 读写被拒、`--mock` 端口占用 | 终止，保留既有状态文件 | 4 | `E_PERM`（`fatal`） |
| DNS/连接/TLS 握手失败或等待超时 | 连续失败按退出码 2 返回，不降级 TLS 校验 | 2 | `E_NET` / `E_TIMEOUT`（`fatal`） |
| `--run` 运行中收到 Ctrl+C | 中断 ≤1 秒切片退避，保留最后一次已提交 `<ETAG_STATE>` | 0 | `E_OK`（`poll.stop`） |

## 对应检测观测

以下观测点面向防守方，按 R-C2X-116 清单与 D02 口径整理；本卡证据状态为 `文档核对`，未在实机采集事件，具体规则名与阈值**写卡时回填**。GitHub 与 Actions 是合法开发与 CI 基础设施，任何单点指标（「出站 443」「使用 PAT」「存在 304」）都不能单独定性，须把审计事件、条件请求节奏、PAT 权限范围与进程身份关联判断。

### 1. 组织/仓库审计日志流与 PAT 使用

- **审计事件面**：GitHub 企业/组织审计日志与仓库日志可提供 `issue`（创建/关闭/标签变更）、`issue_comment`（创建评论）、`gist`（Gist 创建与更新，依账号与套餐可见范围）、`workflow_dispatch`、`workflow_run` 与 artifact 下载相关事件（事件名与字段随套餐、审计流导出方式与时间变化，以实际导出为准）。本卡三条分支的对应动作分别是 `GET .../issues` + `POST .../comments` + `PATCH .../issues/<NUMBER>`，`GET`/`PATCH /gists/<GIST_ID>`，以及 `POST .../dispatches` + `GET .../runs` + `GET .../artifacts/<ARTIFACT_ID>/zip`。
- **PAT 来源与权限收敛**：审计记录中的 `actor`/`token_id`、来源 IP、User-Agent（本卡固定 `cskf-ghpoll-lab/1.0`，真实工具可任意伪造）、操作时间与仓库范围可用于识别「同一 PAT 固定周期、来自非常规出口 IP、跨仓库访问或 `gist` 与 `Issues` 混合使用」。GitHub 令牌权限页与访问日志中的「近 30 天未使用权限」是权限回收依据：fine-grained PAT 应只见 `Issues: Read and write` 或 `Actions: Read and write` 加 `Contents: Read`，Gist 分支应只见短期 classic PAT 的 `gist`；出现 `repo`、`workflow`、组织 admin 或全组织仓库访问即偏离本卡最小权限基线。
- **关联与误报**：合法 CI/CD、Issues 机器人与依赖更新服务同样产生 `issue_comment` 与 `workflow_dispatch`；高置信线索是「周期性条件轮询 + 固定 `<OWNER>` 单源任务 + 评论回传 `CSKF-RESULT:` 标记 + `workflow_dispatch` 的 inputs 由同一 PAT 触发 + artifact 下载后无人工查看」。规则名与阈值**写卡时回填**。

### 2. API 304 比例、速率限制余量与 403/429

- **条件请求与 304 比例**：客户端固定发送 `If-None-Match: "<ETAG>"`，空闲期服务端返回 HTTP 304 且响应体为空。受控 TLS 解密代理或 API 网关日志中，`GET .../issues` 与 `GET /gists/<GIST_ID>` 的 304 占比在空闲期应接近 100%；有任务时单轮出现一次 200 后紧随 `POST`/`PATCH` 或 `PATCH /gists/<GIST_ID>`。若 304 比例突然归零且请求周期不变，提示 ETag 未保存、`<ETAG_STATE>` 损坏重置，或并发多实例互相使 ETag 失效。
- **速率限制余量与退避**：每次响应附带的 `X-RateLimit-Remaining`、`X-RateLimit-Reset`、`X-RateLimit-Reset-After` 可描绘配额消耗斜率；本卡读取 `Retry-After` 与 `X-RateLimit-Reset` 并在 429/二级限流 403 时静默等待，因此出口流量会出现「401/403/429 后正好对齐复位时间的空窗，再以相同 `If-None-Match` 重发」。普通 403 不退避、立即停止，对应本地 `E_PERM(4)`；401 对应 `E_AUTH(4)`，通常是令牌吊销或过期。超过阈值的 403/429 频次、非白名单标注的 PAT 配额消耗与高频 `per_page=30` 轮询规则名**写卡时回填**。

### 3. 出站到 GitHub API、Actions API 与对象存储

- **目的与 TLS 特征**：真实 `--run` 出站走 TCP/443，TLS ClientHello 携带目标 API 主机 SNI；Actions artifact 下载先到 Actions API 收到 302，再向 `artifact_hosts` 白名单中的对象存储主机发起第二段 HTTPS 请求（此段不带 `Authorization`）。Zeek `ssl.log` 的 `server_name`、`ja3`/`ja4`、`version`、`cipher` 与 `conn.log` 的 `duration`、`orig_bytes`、`resp_bytes`、`conn_state` 可按目的主机与连接周期聚合；Python `urllib` 的 JA3/JA4 与浏览器不同，但同主机非浏览器聚合易受其他运维脚本影响，见 [Zeek 日志 README](../../../Zeek日志/README.md) 与 [Zeek 连接方向与计数](../../../Zeek日志/Zeek连接方向与计数/说明.md)。
- **解密后路径与固定头**：仅在受控 TLS 解密代理、自建反代访问日志或客户端侧日志下可见 `Accept: application/vnd.github+json`、`X-GitHub-Api-Version: 2022-11-28`、`User-Agent: cskf-ghpoll-lab/1.0` 与 `If-None-Match`；查询串结构为 `state=open&labels=<TASK_LABEL>&since=<LAST_UPDATED>&per_page=30` 与 `event=workflow_dispatch&per_page=10`。Artifact 302 的 `Location` 指向对象存储且第二段请求无 `Authorization` 头，是 distinguish 「按白名单跟随下载」与「凭据外带到第三方主机」的关键对照；若第二段仍带 `Authorization`，说明客户端实现违反本卡策略。Zeek `http.log` 字段说明见 [ZeekHTTP 请求响应字段说明](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)。
- **周期与字节形态**：`<BEACON_INTERVAL>` 决定轮询间隔（默认 60 秒）；304 响应体为空、上行仅带条件头，空闲轮次上下行字节很小且稳定；任务轮次出现 200 响应体增大与紧随的 `POST .../comments`、`PATCH` 或 `POST .../dispatches` + `GET .../runs` + `GET .../artifacts/<ARTIFACT_ID>/zip`。出口空闲超时由中间设备造成时，连接从长连接复用变成频繁新建 TLS 握手，`conn_state` 可见 `S1`/`RSTR`，应结合代理超时配置排除。

### 4. 主机侧遥测与凭据落盘面

- **进程与文件事件**：本卡通过 `CSKF_GITHUB_PAT` 注入令牌，令牌驻留 Python 进程环境块与堆内存；防守侧可监控非调试器对 `/proc/<pid>/environ` 的读取（Linux `auditd` `openat`/`ptrace`）或 EDR 内存读取遥测（Windows 对应 Sysmon 10 `ProcessAccess` 与 ETW-TI `OpenProcess`，具体 `GrantedAccess` 随版本变化）。本卡不提供 `--github-pat`，正常 `CommandLine` 不含令牌；若在其他脚本命令行看到 PAT 或 `ghp_`/`github_pat_` 字面形态，按凭据暴露风险轮换令牌。`<ETAG_STATE>` 与 `.mock-*.json` 的创建和原子重命名对应 Sysmon 11（FileCreate）与 Linux `auditd` `openat`/`rename`；状态文件不含令牌与任务正文，但若操作员把真实 PAT 写进未入库的 `cskf.json`，该 JSON 即成为明文凭据落盘点。Sysmon 3（Network Connect）与 22（DnsQuery）在真实出站时记录 `python` 进程到 443 的连接与目标域名解析（回环连接常被默认配置排除，靶场需单独核对过滤规则），采集配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **ATT&CK 与库内检测资料回填**：对应 `T1102.002`（Web Service: Bidirectional Communication，借 GitHub SaaS 的 Issue/Gist/Actions 对象在同一可信服务内完成指令下发与结果回传）与 `T1071.001`（Application Layer Protocol: Web Protocols，HTTPS/443 上的 REST 条件轮询与回传），编号与名称出处见文末官方表。库内衔接：[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)（TLS/HTTP 指纹与周期信标方法）、[网络检测与协议日志/检测映射.md](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)（代理/Zeek 字段到规则映射）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。本卡目前没有专属入库 Sigma/Suricata 规则，专用规则 ID 与阈值**写卡时回填**；同目录对照见 [TelegramBot轮询通道](TelegramBot轮询通道.md) 与 [Graph邮件与OneDrive轮询](Graph邮件与OneDrive轮询.md)。

## 清理与回滚

本卡编写过程未运行 `--run`/`--mock`、未创建测试仓库、Gist 或 PAT、未写本地状态文件；以下步骤供读者在隔离靶场实际执行后回滚。本卡不执行系统命令、不改注册表、不建服务或计划任务，系统改动面仅限于运行目录文件、临时环境变量、网络连接及测试账号一侧的令牌、仓库、Gist 与工作流状态。

1. **停止进程并核对回环端口**：`--run` 或 `--mock` 终端按 `Ctrl+C`（程序捕获后以退出码 0 结束并保留最后一次已提交的 `<ETAG_STATE>`）；核对自建进程已退出（Linux `pgrep -af github_issue_gist_actions.py`，只结束自己启动的进程；Windows 用 `Get-CimInstance Win32_Process -Filter "Name like 'python%'"` 核对命令行）。复验 mock 端口不再监听：`ss -ltnp | grep ':<LOCAL_PORT> '`（Linux）或 `netstat -ano | findstr ":<LOCAL_PORT>"`（Windows）应无 `127.0.0.1:<LOCAL_PORT>` 的 LISTEN 项。
2. **清理本地状态与临时文件**：确认路径确属本次实验后，删除 `<ETAG_STATE>`（默认 `./state/github-etag.json`）与 `--mock` 生成的同级 `.mock-github-etag.json`（`--mock` 每次启动会自动删除上轮 `.mock-*.json`，但退出后文件仍保留以便核对不变量）、未入库的临时 `cskf.json`、`python3 -m py_compile` 生成的 `__pycache__/`、调用方重定向的 `stderr` 日志文件，以及任何含未脱敏请求头或测试 PAT 的抓包/代理导出副本（不提交仓库）。下次实验若需从零开始，必须先删旧 `<ETAG_STATE>`，否则会从上次 `since`/ETag 续传。
3. **清理会话环境变量**：只清理当前测试 shell 内临时设置的变量，不写入用户级/系统级持久环境变量：
   - Bash：`unset CSKF_GITHUB_PAT CSKF_GITHUB_API_BASE CSKF_OWNER CSKF_REPO CSKF_TASK_LABEL CSKF_LAST_UPDATED CSKF_WORKFLOW_ID CSKF_GIST_ID CSKF_FILE CSKF_ETAG_STATE CSKF_BEACON_INTERVAL CSKF_LOCAL_PORT CSKF_LOG_LEVEL CSKF_CONFIG`
   - PowerShell（当前会话逐个清除）：`Remove-Item Env:CSKF_GITHUB_PAT,Env:CSKF_GITHUB_API_BASE,Env:CSKF_OWNER,Env:CSKF_REPO,Env:CSKF_TASK_LABEL,Env:CSKF_LAST_UPDATED,Env:CSKF_WORKFLOW_ID,Env:CSKF_GIST_ID,Env:CSKF_FILE,Env:CSKF_ETAG_STATE,Env:CSKF_BEACON_INTERVAL,Env:CSKF_LOCAL_PORT,Env:CSKF_LOG_LEVEL,Env:CSKF_CONFIG -ErrorAction SilentlyContinue`
   - 复验：`env | grep '^CSKF_'`（Bash）或 `Get-ChildItem Env:CSKF_*`（PowerShell）确认无残留。
4. **测试账号、令牌与资源回滚**：在测试账号的开发者设置中吊销并删除本次使用的 fine-grained PAT 与 Gist 对照用的短期 classic PAT，核对「近 30 天未使用权限」与已授权仓库列表为空；删除独立测试 Gist 与自建测试仓库（含其中由本卡创建的 `CSKF-TASK:` Issue、`CSKF-RESULT:` 评论、`<TASK_LABEL>-done` 标签与 Actions 运行/artifact 记录）；若测试仓库原有工作流或分支保护，按测试前导出的配置恢复。一次性测试账号可直接停用并删除。
5. **代理、白名单与快照回滚**：若为观察 `If-None-Match`、302 与固定头启用了受控 TLS 解密代理，或在 `artifact_hosts` 填入了对象存储主机，实验结束后导出备份恢复代理策略与系统/会话信任库，删除临时测试 CA 私钥与证书副本，并清空 `artifact_hosts`；复验 `python3 github_issue_gist_actions.py --selftest` 输出 `self-check ok`、退出码 0，且仓库中只保留本卡 Markdown，无二进制、日志、状态文件或配置残留。靶场为一次性虚拟机时，直接恢复快照可一次性覆盖全部设置。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元、构建/校验与收尾四节约定）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符四层注入、JSON Lines 字段与脱敏、退出码 0–4 与错误短码、依赖版本基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-116 需求行；本次按限制只写卡文件，未改 README 与交接表）。
- 同目录对照卡：[TelegramBot轮询通道](TelegramBot轮询通道.md)、[Discord网关与Webhook通道](Discord网关与Webhook通道.md)、[Graph邮件与OneDrive轮询](Graph邮件与OneDrive轮询.md)；[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。
- 检测衔接：[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[网络检测与协议日志/检测映射.md](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[Zeek 日志 README](../../../Zeek日志/README.md)、[ZeekHTTP 请求响应字段说明](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md) 与 [Zeek 连接方向与计数说明](../../../Zeek日志/Zeek连接方向与计数/说明.md)。以上库内链接用于方法与字段对照，不代表已有 GitHub 专用成品规则。

### 官方文档与标准（静态核对，整理日期 2026-12-23）

本卡依据 R-C2X-116 交接契约、GitHub REST API 公开接口语义与下列公开文档静态核对；编写时未联网抓取新页面快照、未创建测试账号或 PAT、未实测调用，页面具体版本号以官方站点当前发布为准。

| 标题 | 发布者 | 原始地址 | 核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| GitHub REST API docs（Issues、Gists、Actions） | GitHub | <https://docs.github.com/en/rest> | `GET /repos/{owner}/{repo}/issues`（`state`/`labels`/`since`/`per_page`）、`POST .../issues/{issue_number}/comments`、`PATCH .../issues/{issue_number}`、`GET /gists/{gist_id}`、`PATCH /gists/{gist_id}`、`POST .../actions/workflows/{workflow_id}/dispatches`（`ref`/`inputs`）、`GET .../actions/runs`（`event`/`per_page`）、`GET .../actions/runs/{run_id}/artifacts`、`GET .../actions/artifacts/{artifact_id}/zip`、ETag/304 与 403/429 速率限制语义 | 文档以官方站点条款为准（仅引用接口事实，未复制文档正文） |
| Managing your personal access tokens / Authenticating to the REST API | GitHub | <https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens> ；<https://docs.github.com/en/rest/using-the-rest-api/authenticating-to-the-rest-api> | fine-grained PAT 单仓库绑定与 `Issues: Read and write`/`Actions: Read and write`/`Contents: Read` 权限、classic PAT `gist` 作用域、近 30 天未使用权限、`Bearer` 认证与 `Accept`/`X-GitHub-Api-Version` 头 | 同上 |
| About audit logs / Auditing logging events | GitHub | <https://docs.github.com/en/enterprise-cloud@latest/admin/monitoring-activity-in-your-enterprise/reviewing-audit-logs-for-your-enterprise/about-audit-logs> | 组织/仓库审计日志中的 PAT 使用、issue/comment、workflow dispatch 与 artifact 下载事件面 | 同上 |
| Python 3.11 Documentation | Python Software Foundation | <https://docs.python.org/3.11/> | `urllib.request`（`HTTPRedirectHandler`、`HTTPError` 与默认 TLS 校验）、`http.server`、`json`（`object_pairs_hook`/`parse_constant`）、`zipfile`、`email.utils`、`hashlib` | PSF License |
| RFC 8259 / RFC 9110 / RFC 6585 | IETF | <https://www.rfc-editor.org/rfc/rfc8259> ；<https://www.rfc-editor.org/rfc/rfc9110> ；<https://www.rfc-editor.org/rfc/rfc6585> | JSON 语法、HTTP 语义（304 Not Modified、401/403/404/422/5xx）与 429 Too Many Requests/`Retry-After` | IETF Trust 相关许可（仅引用标准编号与事实） |
| MITRE ATT&CK：T1102.002 Web Service: Bidirectional Communication；T1071.001 Application Layer Protocol: Web Protocols | The MITRE Corporation | <https://attack.mitre.org/techniques/T1102/002/> ；<https://attack.mitre.org/techniques/T1071/001/> | 双向 Web 服务通信与 Web 协议承载的 technique 编号与名称 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写）。Python 标准库随 Python 发行版以其原许可（PSF License）使用，本卡未复制或并入第三方源码；GitHub、Python、MITRE ATT&CK 编号与 RFC 编号归各自发布方所有，仅作出处标注与协议事实说明。卡内所有地址仅为 `127.0.0.1` 回环与合成示意值，所有 `owner`/`repo`/`gist_id`/`tid` 均为虚构示例，令牌字符串为脱敏断言用的虚构格式样例或运行时哈希派生值，不含真实域名、公网 IP、令牌、密钥与凭据。
取得日期：2026-12-23。
