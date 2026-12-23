# Discord Webhook/Bot 网关通道（R-C2X-114）
语言/运行时：Python 3.11+（默认 `--selftest` 仅标准库；`--run` 实时模式需异步 HTTP/WS 客户端） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台） ｜ 依赖与版本：Python 3.11+ 标准库；`--run` 需 `websockets>=12.0,<16` 与 `httpx>=0.27`（离线自检不导入，校验方式见 `构建：`/`校验：`） ｜ 前提与权限：仅已授权隔离靶场或本机回环；`<DISCORD_API_BASE>` 指向 `127.0.0.1` 自建 mock 服务（出站 443 与测试证书只在真实靶场另行配置）；bot scope 仅 `bot`，频道权限仅 View Channels、Read Message History、Send Messages；特权 intent 仅对测试应用开启；bot token 只经环境变量 `<BOT_TOKEN>` 注入 ｜ 动作：Bot 网关 `GET <DISCORD_API_BASE>/v10/gateway/bot → WSS → Hello(op 10) → Identify(op 2, intents=GUILDS|GUILD_MESSAGES|MESSAGE_CONTENT) → Heartbeat(op 1) → MESSAGE_CREATE 过滤 → POST .../channels/<CHANNEL_ID>/messages(message_reference 回复) → 保存 session_id/seq 后 Resume(op 6)`；Webhook 仅 `POST .../api/webhooks/<WEBHOOK_ID>/<WEBHOOK_TOKEN>?wait=true` 回传结果，收任务另用 `GET .../messages?after=<LAST_MESSAGE_ID>&limit=100` 轮询 ｜ 占位符：`<DISCORD_API_BASE>`、`<BOT_TOKEN>`、`<GUILD_ID>`、`<CHANNEL_ID>`、`<WEBHOOK_ID>`、`<WEBHOOK_TOKEN>`、`<TASK_PREFIX>`、`<LAST_MESSAGE_ID>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-114，面向防守方与学习者，在**离线隔离靶场**中说明 Discord 风格的 Bot 网关长连接与 Webhook 单向出站两条通道的组成、运行条件和检测观测。程序 `discord_gateway_lab.py` 按同一套配置、占位符、JSON Lines 日志与退出码实现两条分支：网关分支演示 `GET /v10/gateway/bot` 取地址、WSS 长连接、`Hello`/`Identify`/`Heartbeat`/`MESSAGE_CREATE`/`message_reference` 回复与 `Resume`；Webhook 分支演示 `?wait=true` 仅回传结果，以及用 `after=<LAST_MESSAGE_ID>&limit=100` 轮询补收任务。默认 `--selftest` 只用标准库在内存中跑通状态机与错误码分支，不联网、不绑定端口、不导入第三方依赖；`--run` 在 `127.0.0.1` 自建 mock API 与网关服务完成端到端复现。

安全边界：本卡只使用本机回环地址、自建测试服务、测试证书（实时靶场自建）与占位符，**不写真实域名、公网 IP、密钥、令牌或外部服务地址**；`<DISCORD_API_BASE>` 默认 `https://127.0.0.1:8443` 且代码校验目标主机必须落在回环或 `.test` 保留域，拒绝把占位地址解析到公网。bot 只授予 `bot` scope 与三个最小频道权限，特权 `MESSAGE_CONTENT` intent 仅在自建测试应用开启；webhook 放入单独测试频道且只用于结果出站。程序不执行任务正文、不生成或运行载荷、不做持久化，任务仅以 `echo` 式摘要回执演示；下文所有 ID、令牌形态与时间均为虚构示意值。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。帧与信封不套用 [协议与帧格式约定](../协议与帧格式约定.md)（D03）的 4 字节长度前缀，也不调用 [server/API契约](../server/API契约.md)（D04）的 `/register`、`/poll`、`/result`；D02 的占位符、日志字段、退出码与错误短码用于本卡。相近的信箱式通道见 [Slack接触点](../caldera/Slack接触点.md) 与 [云SaaS轮询](../channel/云SaaS轮询.md)，审计与停止条件见 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)，认领行见 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)。本卡为静态撰写与文档核对，**未访问任何外部 SaaS、未编译二进制、未采集实机事件**，证据状态为 `文档核对`。

### 调用链关键约定与易错点

1. **路径前缀与鉴权头不要混写**。清单给出的网关地址端点为 `GET <DISCORD_API_BASE>/v10/gateway/bot`（`Authorization: Bot <BOT_TOKEN>`），消息 REST 端点为 `POST <DISCORD_API_BASE>/api/v10/channels/<CHANNEL_ID>/messages` 与 `GET <DISCORD_API_BASE>/api/v10/channels/<CHANNEL_ID>/messages?after=<LAST_MESSAGE_ID>&limit=100`（同为 `Authorization: Bot <BOT_TOKEN>`），webhook 端点为 `POST <DISCORD_API_BASE>/api/webhooks/<WEBHOOK_ID>/<WEBHOOK_TOKEN>?wait=true`（令牌在 URL 路径内，**不带** `Authorization` 头）。本卡逐字保留清单路径，不在代码里拼官方外部域名；`<DISCORD_API_BASE>` 末尾不带 `/`，本地 mock 同时提供 `/v10/...` 与 `/api/v10/...` 两组路由。
2. **intents 位掩码与 4014 关闭码**。`GUILDS = 1<<0 = 1`、`GUILD_MESSAGES = 1<<9 = 512`、`MESSAGE_CONTENT = 1<<15 = 32768`，合计 `34281`。`MESSAGE_CONTENT` 是特权 intent：测试应用后台未开启时，服务器在 `Identify` 之后直接以关闭码 `4014` 断开网关，不是 HTTP 401；此时程序按 `E_PERM`（退出 4）停止，不自动降级为不带 `MESSAGE_CONTENT` 的 Identify，避免静默改变检测面。若请求了清单之外的 intent，测试服务可回 `4013`。
3. **`Hello`、心跳与 `seq`**。收到 `Hello`（op 10）后取 `heartbeat_interval`（清单观测约 41 秒，mock 默认 41250 ms），按该间隔发 `Heartbeat`（op 1），`d` 为已收到的最新 `s`（未收到 dispatch 时为 `null`），等待 `Heartbeat ACK`（op 11）；漏 ACK 判 `E_TIMEOUT`（退出 2）。本卡在同一个接收循环里用 `asyncio.wait_for(recv, timeout=heartbeat_interval/1000)` 触发心跳，避免双任务同时读写同一 WebSocket。
4. **`Identify` 与 `READY` 的自身份识别**。`Identify`（op 2）携带 `token`、`intents` 与 `properties`（`$os`/`$browser`/`$device`），`compress: false` 便于教学抓包；`READY`（op 0，`t="READY"`）返回 `session_id`、`user.id` 与初始 `seq`。`user.id` 必须保存，供入站过滤排除自身消息。
5. **`MESSAGE_CREATE` 四重过滤与 `message_reference` 回复**。仅处理 `guild_id == <GUILD_ID>`、`channel_id == <CHANNEL_ID>`、正文以 `<TASK_PREFIX>` 开头、`author.bot == false` 且 `author.id != self_user_id` 的消息；既排除自身回执造成自激循环，也排除其他 bot 的消息。回复走 `POST .../messages`，请求体带 `message_reference: {"message_id": <原消息ID>, "fail_if_not_exists": false}` 与 `allowed_mentions: {"parse": []}`，避免推送 @ 提醒。
6. **`Resume` 与 `Invalid Session` 的分工**。断线（网络断开、op 7 `Reconnect`、非致命关闭码）时**保留 `session_id` 与 `seq`**，重连后发 `Resume`（op 6，`d` 含 `token`、`session_id`、`seq`），成功以 `RESUMED`（op 0）继续；只有收到 `Invalid Session`（op 9，`d=false`）或关闭码 `4007`（无效 seq）/`4009`（会话超时）才清空会话并重新 `Identify`（op 9 `d=true` 表示可恢复）。`4004` 为 token 失效（`E_AUTH`），`4014` 为特权 intent 未授权（`E_PERM`），二者不重试。
7. **Webhook 单向出站与轮询补收**。`POST .../api/webhooks/<WEBHOOK_ID>/<WEBHOOK_TOKEN>?wait=true` 只回传结果，`wait=true` 使响应直接返回新建消息对象；它**不能替代任务入口**。需要收任务时另用 `GET .../channels/<CHANNEL_ID>/messages?after=<LAST_MESSAGE_ID>&limit=100`，Discord 按时间倒序返回，须按雪花 ID 升序处理后把最大 ID 写回 `<LAST_MESSAGE_ID>` 作为下一轮游标；`after` 为排他下界，仅返回严格大于该 ID 的消息。
8. **错误与限流映射**。HTTP `401` → `E_AUTH`（退出 4）、`403` → `E_PERM`（退出 4）、`429` → `E_RATE_LIMIT`（退出 2，按 `retry_after` 退避，上限 300 秒）、`404` → `E_NOT_FOUND`（退出 1）、`5xx` → `E_INTERNAL`（退出 2）；网关关闭码 `4014`/`4004` 分别按 `E_PERM`/`E_AUTH` 归类。所有写请求（发消息、webhook 回传）在 `429` 时最多重试一次，网络超时与 `5xx` 不重发，避免重复结果。
9. **日志脱敏**。`<BOT_TOKEN>` 与 `<WEBHOOK_TOKEN>` 仅存内存，任何日志分支都不输出原文、`Authorization` 头或含 webhook token 的完整路径；URL 只记 scheme、主机、端口与去掉令牌的路径，`msg` 只记任务正文长度与前 16 字节十六进制摘要。D02 固定字段 `session_id`/`task_id` 保持 16 位小写十六进制或空串，网关会话 ID 以 SHA-256 前 16 位写入 `session_id` 字段供关联，不直接落原文。

## 配置、占位符与日志

只列本卡用到的占位符：8 个通道专占位符与 2 个 D02 已有项；D02 其他占位符（`<C2_HOST>`、`<AUTH_TOKEN>`、`<TLS_CA>` 等）本卡不使用，不列。默认值只用于隔离靶场，不是可部署配置；本卡新增占位符按 D02 统一规则映射 JSON 字段与 `CSKF_*` 环境变量（D02/D18 表登记由维护者合并）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<DISCORD_API_BASE>`（本卡新增） | url，默认 `https://127.0.0.1:8443`；绝对 `http(s)`、末尾不带 `/`、无 userinfo/查询串/片段，主机限回环或 `*.test` | `discord_api_base` | `CSKF_DISCORD_API_BASE` | 不设命令行 | 网关地址与 REST 消息/webhook 路径的公共基址；离线教学只指向自建测试服务 |
| `<BOT_TOKEN>`（本卡新增） | secret，无默认；仅在环境变量或未入库配置文件提供，长度 16–256、仅 `[A-Za-z0-9._~-]` | `bot_token`（示例留空） | `CSKF_BOT_TOKEN` | 不设命令行 | `Authorization: Bot <BOT_TOKEN>` 与 `Identify`/`Resume` 的 `token`；不打印、不入日志 |
| `<GUILD_ID>`（本卡新增） | string，默认 `100000000000000001`；`^[0-9]{1,32}$`（虚构测试雪花 ID） | `guild_id` | `CSKF_GUILD_ID` | 不设命令行 | 入站消息 `guild_id` 过滤条件 |
| `<CHANNEL_ID>`（本卡新增） | string，默认 `100000000000000002`；`^[0-9]{1,32}$` | `channel_id` | `CSKF_CHANNEL_ID` | 不设命令行 | 入站过滤、REST 发消息与轮询拉消息的目标频道 |
| `<WEBHOOK_ID>`（本卡新增） | string，默认 `100000000000000003`；`^[0-9]{1,32}$` | `webhook_id` | `CSKF_WEBHOOK_ID` | 不设命令行 | Webhook 出站路径中的 ID 段 |
| `<WEBHOOK_TOKEN>`（本卡新增） | secret，无默认；仅在环境变量或未入库配置文件提供，长度 16–256、仅 `[A-Za-z0-9._~-]` | `webhook_token`（示例留空） | `CSKF_WEBHOOK_TOKEN` | 不设命令行 | Webhook URL 令牌段；日志中固定替换为 `***` |
| `<TASK_PREFIX>`（本卡新增） | string，默认 `!cskf-task `；1–64 可见字符，不含换行与控制字符 | `task_prefix` | `CSKF_TASK_PREFIX` | 不设命令行 | 区分任务消息与频道内其他消息的命令前缀 |
| `<LAST_MESSAGE_ID>`（本卡新增） | string，默认 `0`；`0` 或 `^[0-9]{1,32}$` | `last_message_id` | `CSKF_LAST_MESSAGE_ID` | 不设命令行 | 轮询 `after` 排他游标；处理完一批后更新为最大消息 ID |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN/Infinity` |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`（`DEBUG`/`INFO`/`WARN`/`ERROR`） | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 日志过滤级别，低于该级别不写 `stderr` |

本卡程序自有选项：`--selftest`（默认，离线内存自检，不联网、不监听、不写文件）、`--run`（启动 `127.0.0.1` mock API/网关并跑通实时分支）、`--mode bot_gateway|webhook|poll|both`（默认 `both`）、`--rounds <N>`（1–100，默认 1；轮询轮次或网关期望任务数）、`--poll-interval <s>`（1–3600，默认 15）、`--local-port <port>`（1024–65535，默认 8080；mock HTTP 用该端口、WS 用该端口 +1）、`--timeout <s>`（1–120，默认 10）、`--inject <case>`（空 / `4014` / `4004` / `429` / `invalid_session` / `disconnect`，仅 mock 故障注入）。两个令牌只从 `CSKF_*` 环境变量或未入库配置文件读取，不设命令行参数。

合并顺序：`命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值`。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符或环境变量整数解析失败退出 3（`E_VERIFY`）；枚举、范围、URL 主机越界或必填令牌缺失退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（合法 JSON，仅本卡字段；`bot_token` 与 `webhook_token` 留空表示不在该文件提供，运行时由 `CSKF_BOT_TOKEN`/`CSKF_WEBHOOK_TOKEN` 注入本地测试占位值）：

```json
{
  "discord_api_base": "https://127.0.0.1:8443",
  "bot_token": "",
  "guild_id": "100000000000000001",
  "channel_id": "100000000000000002",
  "webhook_id": "100000000000000003",
  "webhook_token": "",
  "task_prefix": "!cskf-task ",
  "last_message_id": "0",
  "log_level": "INFO",
  "poll_interval": 15
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库；`--selftest` 即使令牌为空也可运行。
检测/噪声：读取配置文件不产生网络流量；`config.loaded` 只记合并后的基址、频道与 `bot_token=***`、`webhook_token=***`，不打印配置原文或令牌长度之外的凭据信息；可用 `jq -e . cskf.json` 校验语法。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `discordgateway`）、`event`、`session_id`（16 位小写十六进制或 `""`）、`task_id`（`""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`、`remote_addr`。事件名：`config.load`、`config.loaded`、`fatal`、`selftest.begin`、`selftest.ok`、`gateway.url`、`gateway.connect`、`gateway.hello`、`gateway.identify`、`gateway.resume`、`gateway.ready`、`gateway.resumed`、`gateway.heartbeat`、`gateway.ack`、`gateway.invalid_session`、`gateway.close`、`gateway.reconnect`、`task.recv`、`task.ignored`、`reply.sent`、`webhook.sent`、`poll.get`、`poll.cursor`、`mock.start`、`mock.request`、`mock.ws`。一条虚构的成功流程日志示例（时间戳、字节数与耗时是示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"discordgateway","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: base=https://127.0.0.1:8443 guild=100000000000000001 channel=100000000000000002 bot_token=*** webhook_token=*** mode=both"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"discordgateway","event":"gateway.ready","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"READY: intents=34281 heartbeat_ms=41250"}
{"ts":"2026-12-23T08:00:00.210Z","level":"INFO","component":"discordgateway","event":"task.recv","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"MESSAGE_CREATE accepted: len=14 sha256_prefix=9f86d081884c7d65","bytes":14}
{"ts":"2026-12-23T08:00:00.225Z","level":"INFO","component":"discordgateway","event":"reply.sent","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"reply posted with message_reference","bytes":96,"duration_ms":12}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`session_id` 字段为网关会话的 16 位摘要而非明文，`bot_token`/`webhook_token` 固定写 `***`，不打印 `Authorization` 头、webhook 令牌段与任务正文。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 输出 `self-check ok`；`--run` 完成指定轮次并关闭 mock 服务 |
| 1 | `E_ARG` | 未知参数或缺值；`--mode`/`--inject`/`--log-level` 枚举非法；`--rounds`/`--poll-interval`/`--local-port`/`--timeout` 越界；雪花 ID 或 `<TASK_PREFIX>` 格式不符；`<DISCORD_API_BASE>` 主机不在回环/`.test`；实时模式缺少必填令牌；HTTP 404 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 连接 mock 被拒、网关异常关闭 1006、重连次数耗尽（`E_NET`）；心跳漏 ACK 或单次请求超时（`E_TIMEOUT`）；HTTP 429 且退避后仍失败（`E_RATE_LIMIT`）；HTTP 5xx 或未预期异常（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_NOT_FOUND` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、`NaN/Infinity`、顶层非对象、超 1 MiB（`E_JSON`）；字段类型不符、环境变量整数解析失败、网关帧非法、intents 超集、4013/4007、`--run` 缺少 `websockets`/`httpx` 依赖（`E_VERIFY`）；单帧或响应体超 1 MiB（`E_FRAME`）；资源不存在（`E_NOT_FOUND`） |
| 4 | `E_PERM` / `E_AUTH` | HTTP 401（`E_AUTH`）、403（`E_PERM`）；网关关闭码 4004（`E_AUTH`）、4014 与 4010–4013（`E_PERM`/`E_VERIFY`）；本地回环端口绑定被拒（`E_PERM`） |

构建：`python3 -m py_compile discord_gateway_lab.py`（Python 3.11+；语法检查只需标准库；`--run` 需 `python3 -m pip install "websockets>=12.0,<16" "httpx>=0.27"` 并按官方发行版签名或 SHA-256 校验，生成的 `__pycache__` 用后删除，不提交）。

校验：`python3 discord_gateway_lab.py --selftest`（仅标准库，不需要令牌、不联网、不监听、不写文件；预期 stdout 输出 `self-check ok`、退出码 0；本卡未在编写环境运行，证据状态为文档核对）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `discord_gateway_lab.py`。

### 1. 文件头、协议常量、错误类与运行状态

本段给出 Python 3.11+ 依赖的标准库集合、网关 opcode 与 intents 位掩码、关闭码到 D02 错误短码的映射，以及 `CardError`、`Config`、`SessionState` 三个数据结构。`SessionState` 单独保存 `session_id` 与 `seq`，使断线重连与 `Resume` 不依赖进程内其他状态。

```python
# discord_gateway_lab.py 第 1/11 段：文件头、协议常量、错误类与运行状态
#!/usr/bin/env python3
"""Discord Bot 网关 / Webhook 通道教学实现（R-C2X-114，仅隔离靶场）。

默认 --selftest 仅用标准库在内存中跑通网关状态机、Webhook 出站与 REST 轮询；
--run 在 127.0.0.1 自建 mock API/网关，需 websockets>=12 与 httpx>=0.27。
所有地址、令牌与 ID 均为占位或回环测试值，不访问任何外部 SaaS 服务。
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import secrets
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

# 退出码按 D02 第 5.1 节：0 成功、1 参数、2 网络、3 校验、4 权限。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
# 网关 opcode：收发帧统一以此分派，避免在协议分支里散落魔数。
OP_DISPATCH, OP_HEARTBEAT, OP_IDENTIFY = 0, 1, 2
OP_RESUME, OP_RECONNECT, OP_INVALID_SESSION = 6, 7, 9
OP_HELLO, OP_HEARTBEAT_ACK = 10, 11
# 仅启用清单允许的三个 intent：GUILDS(1<<0)、GUILD_MESSAGES(1<<9)、MESSAGE_CONTENT(1<<15)。
# MESSAGE_CONTENT 是特权 intent，只在测试应用开启；未开启时网关以 4014 关闭，不降级重试。
INTENT_GUILDS = 1 << 0
INTENT_GUILD_MESSAGES = 1 << 9
INTENT_MESSAGE_CONTENT = 1 << 15
ALLOWED_INTENTS = INTENT_GUILDS | INTENT_GUILD_MESSAGES | INTENT_MESSAGE_CONTENT  # 34281
# 网关关闭码到 (D02 短码, 退出码, 说明) 的映射，4014/4004 是重点观测分支。
CLOSE_CODE_MAP: dict[int, tuple[str, int, str]] = {
    4004: ("E_AUTH", EXIT_PERM, "authentication failed or bot token revoked"),
    4014: ("E_PERM", EXIT_PERM, "privileged intents not enabled for test app"),
    4007: ("E_VERIFY", EXIT_VERIFY, "invalid resume seq"),
    4009: ("E_TIMEOUT", EXIT_NET, "session timed out; re-identify required"),
    4010: ("E_VERIFY", EXIT_VERIFY, "invalid shard"),
    4011: ("E_VERIFY", EXIT_VERIFY, "sharding required"),
    4012: ("E_VERIFY", EXIT_VERIFY, "invalid API version"),
    4013: ("E_VERIFY", EXIT_VERIFY, "invalid intents"),
    1006: ("E_NET", EXIT_NET, "abnormal closure without close frame"),
}
# 配置上限 1 MiB、单帧上限 1 MiB、消息正文 2000 字符、默认心跳约 41 秒、退避上限 300 秒。
MAX_CONFIG_BYTES = 1048576
MAX_FRAME_BYTES = 1048576
MAX_MESSAGE_CHARS = 2000
DEFAULT_HEARTBEAT_MS = 41250
DEFAULT_API_BASE = "https://127.0.0.1:8443"
DEFAULT_TASK_PREFIX = "!cskf-task "
DEFAULT_POLL_INTERVAL = 15
RETRY_AFTER_CAP = 300
SNOWFLAKE_RE = re.compile(r"^[0-9]{1,32}$")
SECRET_RE = re.compile(r"^[A-Za-z0-9._~-]{16,256}$")
LAB_HOST_RE = re.compile(r"^(127\.[0-9]+\.[0-9]+\.[0-9]+|\[?::1\]?|localhost|[a-z0-9-]+\.test)$", re.I)
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
INJECT_CASES = {"", "4014", "4004", "429", "invalid_session", "disconnect"}


class CardError(Exception):
    """带 D02 退出码与短码的受控错误；detail 经脱敏后写入 fatal 日志的 err 字段。"""

    def __init__(self, code: int, short: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


@dataclass
class Config:
    """四层合并后的最终配置；令牌字段只保存在内存，任何日志分支都不得输出原文。"""

    discord_api_base: str = DEFAULT_API_BASE
    bot_token: str = ""
    guild_id: str = "100000000000000001"
    channel_id: str = "100000000000000002"
    webhook_id: str = "100000000000000003"
    webhook_token: str = ""
    task_prefix: str = DEFAULT_TASK_PREFIX
    last_message_id: str = "0"
    log_level: str = "INFO"
    poll_interval: int = DEFAULT_POLL_INTERVAL
    rounds: int = 1
    mode: str = "both"
    inject: str = ""
    local_port: int = 8080
    timeout: int = 10
    selftest: bool = True


@dataclass
class SessionState:
    """网关会话进度：session_id 与 seq 是断线恢复的唯一依据，断线时不得清空。"""

    session_id: str = ""
    seq: int | None = None
    self_user_id: str = ""
    heartbeat_ms: int = DEFAULT_HEARTBEAT_MS
    last_ack: float = 0.0
    identify_count: int = 0
    resume_count: int = 0
    reconnect_count: int = 0
    invalid_session_count: int = 0
    handled_ids: set[str] = field(default_factory=set)
    last_message_id: str = "0"
    tasks_seen: int = 0
    replies_sent: int = 0
```
条件：见卡头前提；本段只做标准库导入、常量与数据结构声明，无网络或文件操作；`--selftest` 不引入 `websockets`/`httpx`。
检测/噪声：无独立行为，随主流程（配置合并、网关 handshake、Webhook 出站与轮询）触发；本段不产生任何可观测事件。

### 2. 日志、脱敏与 HTTP/关闭码分类

本段实现 D02 第 4 节 JSON Lines 日志与脱敏辅助：`utc_now` 生成 UTC 毫秒时间戳，`short_digest` 把网关会话 ID 折叠为合规的 16 位十六进制，`sanitize_url` 去掉查询串与 webhook 令牌段，`emit_log` 按 `<LOG_LEVEL>` 过滤并写 `stderr`；`http_error_kind`、`close_error_kind` 与 `retry_after_seconds` 统一错误码与退避口径。

```python
# discord_gateway_lab.py 第 2/11 段：日志、脱敏与 HTTP/关闭码分类
# utc_now：返回 RFC 3339 UTC 毫秒时间戳（带 Z），供 D02 日志 ts 字段使用。
def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"


# short_digest：把任意长度标识折叠为 16 位小写十六进制，保证日志 session_id 字段符合 D02 格式。
def short_digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16] if value else ""


# sanitize_url：去掉查询串、片段与 userinfo，并把 webhook 路径中的令牌段替换为 ***，供日志与报错使用。
def sanitize_url(url: str) -> str:
    try:
        p = urlparse(url)
    except ValueError:
        return "***"
    parts = [s for s in p.path.split("/") if s]
    # webhook 形态为 /api/webhooks/<id>/<token>：末段固定脱敏，不泄露任何路径令牌。
    if len(parts) >= 3 and parts[-3] == "webhooks":
        parts[-1] = "***"
    host = p.hostname or ""
    netloc = f"[{host}]" if ":" in host else host
    if p.port:
        netloc = f"{netloc}:{p.port}"
    return urlunparse((p.scheme, netloc, "/" + "/".join(parts), "", "", ""))


# safe_msg：输出日志/异常文本前替换两个令牌原文，并剥离 URL 查询串，防止误带凭据。
def safe_msg(text: str, cfg: Config) -> str:
    out = str(text)
    for secret in (cfg.bot_token, cfg.webhook_token):
        # 仅替换非空占位值，避免把空串当作通配符破坏日志文本。
        if secret:
            out = out.replace(secret, "***")
    return re.sub(r"(https?://[^\s\"']+?)\?[^\s\"']*", r"\1?***", out)[:256]


# emit_log：向 stderr 写一行 D02 JSON Lines；低于 log_level 的条目直接丢弃，写失败不影响退出码。
# state 非空且已有网关 session_id 时写入其 16 位摘要，否则 session_id 固定空串；task_id 恒空串。
def emit_log(level: str, event: str, rc: int, msg: str, cfg: Config,
             *, state: SessionState | None = None, err: str = "",
             bytes_count: int = -1, duration_ms: int = -1,
             remote_addr: str = "") -> None:
    if LOG_LEVELS.get(level, 1) < LOG_LEVELS.get(cfg.log_level, 1):
        return
    rec: dict[str, Any] = {
        "ts": utc_now(), "level": level, "component": "discordgateway",
        "event": event,
        "session_id": short_digest(state.session_id) if state and state.session_id else "",
        "task_id": "", "rc": rc,
        "msg": safe_msg(msg.replace("\n", " ")[:256], cfg),
    }
    # 可选字段只在有值时出现，不写 null 占位；err 同样经脱敏与限长。
    if err:
        rec["err"] = safe_msg(err, cfg)[:256]
    if bytes_count >= 0:
        rec["bytes"] = bytes_count
    if duration_ms >= 0:
        rec["duration_ms"] = duration_ms
    if remote_addr:
        rec["remote_addr"] = remote_addr
    sys.stderr.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stderr.flush()


# http_error_kind：把 REST 状态码映射为 D02 短码与退出码，429 与 5xx 按可恢复网络类处理。
def http_error_kind(status: int, body: str = "") -> tuple[str, int, str]:
    if status == 401:
        return "E_AUTH", EXIT_PERM, "HTTP 401: bot token or webhook token rejected"
    if status == 403:
        return "E_PERM", EXIT_PERM, "HTTP 403: missing scope or channel permission"
    if status == 404:
        return "E_NOT_FOUND", EXIT_ARG, "HTTP 404: channel, webhook or message not found"
    if status == 429:
        return "E_RATE_LIMIT", EXIT_NET, "HTTP 429: rate limited"
    if status == 400:
        return "E_ARG", EXIT_ARG, "HTTP 400: invalid request body or parameters"
    if status >= 500:
        return "E_INTERNAL", EXIT_NET, f"HTTP {status}: upstream service unavailable"
    return "E_VERIFY", EXIT_VERIFY, f"HTTP {status}: unexpected response"


# close_error_kind：把网关 WebSocket 关闭码映射为 D02 短码与退出码，未列出的码归 E_NET。
def close_error_kind(code: int) -> tuple[str, int, str]:
    return CLOSE_CODE_MAP.get(code, ("E_NET", EXIT_NET, f"gateway closed with code {code}"))


# retry_after_seconds：从 JSON 体或 Retry-After 头读取退避秒数，封顶 300 秒并允许小数。
def retry_after_seconds(body: str, header_value: str = "") -> float:
    raw = ""
    try:
        obj = json.loads(body) if body else {}
        if isinstance(obj, dict) and isinstance(obj.get("retry_after"), (int, float)):
            raw = str(obj["retry_after"])
    except (ValueError, TypeError):
        pass
    if not raw and header_value:
        raw = header_value.strip()
    try:
        return min(max(float(raw), 0.0), RETRY_AFTER_CAP)
    except ValueError:
        return 1.0
```
条件：见卡头前提；本段另需 `stderr` 可写；`emit_log` 写失败不改变流程退出码。
检测/噪声：无独立行为，随主流程触发；日志为本程序自产记录而非系统遥测，`safe_msg` 与 `sanitize_url` 保证日志不出现 `<BOT_TOKEN>`、`<WEBHOOK_TOKEN>` 或 `Authorization` 头。

### 3. 严格 JSON 读取与四层配置合并

本段实现 D02 第 3 节的四层配置优先级（命令行 > `CSKF_*` > JSON > 默认值）与完整校验：拒绝 BOM、重复键、`NaN/Infinity`、超 1 MiB 与顶层非对象；校验 URL 主机只落在回环或 `.test`，从代码层面阻止离线靶场误连外部地址；实时模式才要求两个令牌非空。

```python
# discord_gateway_lab.py 第 3/11 段：严格 JSON 读取与四层配置合并
# _no_duplicate_keys：object_pairs_hook 实现，遇到重复键按 E_JSON 拒绝（RFC 8259 未要求但 D02 禁止）。
def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise CardError(EXIT_VERIFY, "E_JSON", f"duplicate JSON key: {key}")
        out[key] = value
    return out


# _reject_constant：拒绝 JSON 的 NaN/Infinity/-Infinity 扩展字面量。
def _reject_constant(token: str) -> Any:
    raise CardError(EXIT_VERIFY, "E_JSON", f"invalid JSON constant: {token}")


# load_json_object：读取 ≤1 MiB 的 UTF-8 无 BOM JSON 对象；显式路径缺失 E_ARG，读取被拒 E_PERM。
def load_json_object(path: str, explicit: bool) -> dict[str, Any]:
    try:
        with open(path, "rb") as fp:
            raw = fp.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError:
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file not found") from None
        return {}
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "config file read denied") from None
    except OSError as exc:
        raise CardError(EXIT_ARG, "E_ARG", f"config file open failed: {exc.strerror}") from None
    if len(raw) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config file exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "UTF-8 BOM is not allowed")
    try:
        text = raw.decode("utf-8")
        obj = json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError) as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"invalid config JSON: {exc}") from None
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top level must be an object")
    return obj


# env_str / env_int：读取 CSKF_* 环境变量；空串视为未设置，整数解析失败归 E_VERIFY。
def env_str(name: str) -> str | None:
    value = os.environ.get(name)
    return value if value else None


def env_int(name: str) -> int | None:
    raw = env_str(name)
    if raw is None:
        return None
    try:
        return int(raw, 10)
    except ValueError:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{name} is not a decimal integer") from None


# merged：按命令行 > 环境变量 > JSON 字段 > 默认值取单一字段，同时检查 JSON 字段类型。
def merged(cli: Any, env_name: str, json_key: str, obj: dict[str, Any],
           default: Any, expect: type) -> Any:
    if cli is not None:
        return cli
    env_val = env_str(env_name)
    if env_val is not None:
        if expect is int:
            try:
                return int(env_val, 10)
            except ValueError:
                raise CardError(EXIT_VERIFY, "E_VERIFY", f"{env_name} is not an integer") from None
        return env_val
    if json_key in obj:
        val = obj[json_key]
        # bool 是 int 的子类，整数与布尔必须严格区分，避免 true 被当成 1。
        if expect is int and (isinstance(val, bool) or not isinstance(val, int)):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"config field {json_key} must be int")
        if expect is str and not isinstance(val, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"config field {json_key} must be string")
        return val
    return default


# validate_config：校验最终配置的格式、范围与离线边界；need_live 时检查实时模式必填令牌。
def validate_config(cfg: Config, need_live: bool) -> None:
    parsed = urlparse(cfg.discord_api_base)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or \
            parsed.password or parsed.query or parsed.fragment or cfg.discord_api_base.endswith("/"):
        raise CardError(EXIT_ARG, "E_ARG", "CSKF_DISCORD_API_BASE must be a clean absolute http(s) URL")
    # 离线边界：网关与 REST 基址只允许回环或 .test 保留域，防止把占位配置指向公网服务。
    if not LAB_HOST_RE.fullmatch(parsed.hostname):
        raise CardError(EXIT_ARG, "E_ARG", "CSKF_DISCORD_API_BASE host must be loopback or *.test")
    for name, value in (("guild_id", cfg.guild_id), ("channel_id", cfg.channel_id),
                        ("webhook_id", cfg.webhook_id)):
        if not SNOWFLAKE_RE.fullmatch(value):
            raise CardError(EXIT_ARG, "E_ARG", f"{name} must be 1-32 decimal digits")
    if cfg.last_message_id != "0" and not SNOWFLAKE_RE.fullmatch(cfg.last_message_id):
        raise CardError(EXIT_ARG, "E_ARG", "last_message_id must be 0 or decimal digits")
    if not 1 <= len(cfg.task_prefix) <= 64 or any(ord(c) < 32 or ord(c) == 127 for c in cfg.task_prefix):
        raise CardError(EXIT_ARG, "E_ARG", "task_prefix must be 1-64 visible characters")
    if cfg.bot_token and not SECRET_RE.fullmatch(cfg.bot_token):
        raise CardError(EXIT_ARG, "E_ARG", "bot_token contains illegal characters or length")
    if cfg.webhook_token and not SECRET_RE.fullmatch(cfg.webhook_token):
        raise CardError(EXIT_ARG, "E_ARG", "webhook_token contains illegal characters or length")
    if cfg.log_level not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR")
    if cfg.mode not in ("bot_gateway", "webhook", "poll", "both"):
        raise CardError(EXIT_ARG, "E_ARG", "mode out of range")
    if cfg.inject not in INJECT_CASES:
        raise CardError(EXIT_ARG, "E_ARG", "inject case out of range")
    if not 1 <= cfg.poll_interval <= 3600 or not 1 <= cfg.rounds <= 100 or \
            not 1024 <= cfg.local_port <= 65535 or not 1 <= cfg.timeout <= 120:
        raise CardError(EXIT_ARG, "E_ARG", "poll_interval/rounds/local_port/timeout out of range")
    # 实时分支必须有真实形状的测试令牌；--selftest 使用运行时生成的假测试值，无需外部配置。
    if need_live:
        if not cfg.bot_token or (cfg.mode in ("webhook", "both") and not cfg.webhook_token):
            raise CardError(EXIT_ARG, "E_ARG", "CSKF_BOT_TOKEN / CSKF_WEBHOOK_TOKEN required in --run mode")


# build_config：把 argparse 结果、环境变量、JSON 文件与默认值合并成 Config 并校验。
def build_config(args: argparse.Namespace) -> Config:
    cfg_path = args.config or env_str("CSKF_CONFIG") or "./cskf.json"
    explicit = bool(args.config or env_str("CSKF_CONFIG"))
    obj = load_json_object(cfg_path, explicit)
    cfg = Config()
    cfg.discord_api_base = merged(None, "CSKF_DISCORD_API_BASE", "discord_api_base",
                                  obj, DEFAULT_API_BASE, str)
    cfg.bot_token = merged(None, "CSKF_BOT_TOKEN", "bot_token", obj, "", str)
    cfg.guild_id = merged(None, "CSKF_GUILD_ID", "guild_id", obj, cfg.guild_id, str)
    cfg.channel_id = merged(None, "CSKF_CHANNEL_ID", "channel_id", obj, cfg.channel_id, str)
    cfg.webhook_id = merged(None, "CSKF_WEBHOOK_ID", "webhook_id", obj, cfg.webhook_id, str)
    cfg.webhook_token = merged(None, "CSKF_WEBHOOK_TOKEN", "webhook_token", obj, "", str)
    cfg.task_prefix = merged(None, "CSKF_TASK_PREFIX", "task_prefix", obj, DEFAULT_TASK_PREFIX, str)
    cfg.last_message_id = merged(None, "CSKF_LAST_MESSAGE_ID", "last_message_id", obj, "0", str)
    cfg.log_level = merged(args.log_level, "CSKF_LOG_LEVEL", "log_level", obj, "INFO", str)
    cfg.poll_interval = merged(args.poll_interval, "CSKF_POLL_INTERVAL", "poll_interval",
                               obj, DEFAULT_POLL_INTERVAL, int)
    cfg.rounds, cfg.mode, cfg.inject = args.rounds, args.mode, args.inject
    cfg.local_port, cfg.timeout = args.local_port, args.timeout
    cfg.selftest = not args.run
    validate_config(cfg, need_live=not cfg.selftest)
    return cfg
```
条件：见卡头前提；`--selftest` 跳过实时令牌必填检查，但同样执行离线主机边界校验；显式配置文件路径须为普通可读文件。
检测/噪声：配置读取只在本地文件系统产生读操作，不产生网络流量；未知 JSON 字段按 D02 第 3 节忽略且不打印字段值。

### 4. 网关帧编解码、intents 构造与消息过滤

本段把网关 JSON 帧的组装与校验集中到纯函数：`encode_frame`/`decode_frame` 限制单帧 ≤1 MiB 并校验 `op`/`s`/`t` 类型；`identify_frame`/`resume_frame`/`heartbeat_frame` 分别对应 op 2/6/1；`should_handle_message` 落实 `<GUILD_ID>`、`<CHANNEL_ID>`、`<TASK_PREFIX>`、非自身/非其他 bot 与去重五重判断。

```python
# discord_gateway_lab.py 第 4/11 段：网关帧编解码、intents 构造与消息过滤
# encode_frame：把操作码与载荷编成网关 JSON 文本；超过 1 MiB 按 E_FRAME 拒绝，返回 str 供 websockets.send 使用。
def encode_frame(op: int, data: Any = None, seq: int | None = None, event: str | None = None) -> str:
    frame: dict[str, Any] = {"op": op, "d": data}
    if seq is not None:
        frame["s"] = seq
    if event is not None:
        frame["t"] = event
    text = json.dumps(frame, ensure_ascii=False, separators=(",", ":"))
    if len(text.encode("utf-8")) > MAX_FRAME_BYTES:
        raise CardError(EXIT_VERIFY, "E_FRAME", "gateway frame exceeds 1 MiB")
    return text


# decode_frame：解析收到的网关帧，校验 UTF-8、大小、顶层对象与 op/s/t 字段类型，失败归 E_VERIFY/E_FRAME。
def decode_frame(raw: str | bytes) -> dict[str, Any]:
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if len(raw.encode("utf-8")) > MAX_FRAME_BYTES:
        raise CardError(EXIT_VERIFY, "E_FRAME", "incoming gateway frame exceeds 1 MiB")
    try:
        frame = json.loads(raw)
    except ValueError as exc:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"invalid gateway frame JSON: {exc}") from None
    if not isinstance(frame, dict) or isinstance(frame.get("op"), bool) or \
            not isinstance(frame.get("op"), int) or "d" not in frame:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "gateway frame must be an object with integer op and d")
    if frame.get("s") is not None and (isinstance(frame["s"], bool) or not isinstance(frame["s"], int)):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "gateway frame s must be int or null")
    if frame.get("t") is not None and not isinstance(frame["t"], str):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "gateway frame t must be str or null")
    return frame


# identify_frame：构造 op 2 Identify；intents 严格等于三个允许位之和，token 只进入发送帧不进入日志。
def identify_frame(cfg: Config) -> str:
    payload = {
        "token": cfg.bot_token,
        "intents": ALLOWED_INTENTS,
        "compress": False,
        "properties": {"$os": "cskf-lab", "$browser": "cskf-lab", "$device": "cskf-lab"},
    }
    return encode_frame(OP_IDENTIFY, payload)


# resume_frame：构造 op 6 Resume；只有持有 session_id 与 seq 时才调用，恢复失败由 op 9 兜底。
def resume_frame(cfg: Config, state: SessionState) -> str:
    return encode_frame(OP_RESUME, {
        "token": cfg.bot_token,
        "session_id": state.session_id,
        "seq": state.seq,
    })


# heartbeat_frame：构造 op 1 Heartbeat，d 为最后收到的 seq（未收到 dispatch 时为 None）。
def heartbeat_frame(seq: int | None) -> str:
    return encode_frame(OP_HEARTBEAT, seq)


# describe_intents：返回本次启用 intent 的名称列表，仅供日志核对特权 intent 范围。
def describe_intents(intents: int) -> str:
    names = []
    if intents & INTENT_GUILDS:
        names.append("GUILDS")
    if intents & INTENT_GUILD_MESSAGES:
        names.append("GUILD_MESSAGES")
    if intents & INTENT_MESSAGE_CONTENT:
        names.append("MESSAGE_CONTENT")
    return "|".join(names) if names else "NONE"


# should_handle_message：五重入站过滤；返回 None 表示接受，否则返回拒绝原因供 DEBUG 日志。
def should_handle_message(msg: dict[str, Any], cfg: Config, state: SessionState) -> str | None:
    if msg.get("guild_id") != cfg.guild_id:
        return "guild_id mismatch"
    if msg.get("channel_id") != cfg.channel_id:
        return "channel_id mismatch"
    author = msg.get("author")
    if not isinstance(author, dict):
        return "missing author"
    if author.get("bot") is not False:
        return "author is a bot (self or other bot)"
    if state.self_user_id and author.get("id") == state.self_user_id:
        return "author is self"
    content = msg.get("content")
    if not isinstance(content, str) or not content.startswith(cfg.task_prefix):
        return "task_prefix mismatch"
    if len(content) > MAX_MESSAGE_CHARS:
        return "content exceeds 2000 chars"
    if msg.get("id") in state.handled_ids:
        return "duplicate message id"
    return None


# task_digest：返回去掉前缀后的任务正文、长度与 SHA-256 前 8 字节，供日志只记录摘要不记录正文。
def task_digest(content: str, prefix: str) -> tuple[str, int, str]:
    body = content[len(prefix):].strip()
    return body, len(body.encode("utf-8")), hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
```
条件：见卡头前提；`identify_frame` 与 `resume_frame` 要求 `<BOT_TOKEN>` 已由调用方按 D02 四层合并注入。
检测/噪声：无独立网络行为，随主流程（网关 handshake、消息过滤）触发；帧编解码失败按 `E_FRAME`/`E_VERIFY` 记 `fatal`，不向网关发送半帧。

### 5. 本地回环 mock REST API 与网关服务

本段提供仅在 `127.0.0.1` 监听的 `LabMock`：用标准库 `asyncio.start_server` 实现最小 HTTP/1.1 路由，用 `websockets.serve` 实现网关 WSS/WS 帧交互。全部消息与会话状态保存在进程内存，预置合法任务、其他 bot 消息和错频道消息以验证过滤，并支持 `--inject` 注入 `4014`/`4004`/`429`/`invalid_session`/`disconnect` 故障分支。

```python
# discord_gateway_lab.py 第 5/11 段：本地回环 mock REST API 与网关服务
class LabMock:
    """仅在回环地址提供清单路径的测试服务；状态全在内存，进程退出即消失。"""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.messages: list[dict[str, Any]] = []
        self.next_id = 200000000000000001
        self.http_server: asyncio.AbstractServer | None = None
        self.ws_server: Any = None
        self.http_port = cfg.local_port
        self.ws_port = cfg.local_port + 1
        self._seed()

    def _new_id(self) -> str:
        self.next_id += 1
        return str(self.next_id)

    def _seed(self) -> None:
        # 预置三条消息：合法任务、其他 bot 的消息、错误频道消息，覆盖四重过滤的主要分支。
        cid = self.cfg.channel_id
        gid = self.cfg.guild_id
        self.messages.append({"id": self._new_id(), "guild_id": gid, "channel_id": cid,
                              "author": {"id": "100000000000000042", "bot": False},
                              "content": self.cfg.task_prefix + "ping"})
        self.messages.append({"id": self._new_id(), "guild_id": gid, "channel_id": cid,
                              "author": {"id": "100000000000000043", "bot": True},
                              "content": self.cfg.task_prefix + "from-other-bot"})
        self.messages.append({"id": self._new_id(), "guild_id": gid, "channel_id": "100000000000000099",
                              "author": {"id": "100000000000000044", "bot": False},
                              "content": self.cfg.task_prefix + "wrong-channel"})

    @staticmethod
    async def _send_json(writer: asyncio.StreamWriter, status: int, obj: Any) -> None:
        # 最小 HTTP/1.1 响应：固定 JSON 类型与 Connection: close，便于录制与逐条核对。
        body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        reason = {200: "OK", 401: "Unauthorized", 403: "Forbidden",
                  404: "Not Found", 429: "Too Many Requests"}.get(status, "Internal Server Error")
        head = (f"HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n").encode("ascii")
        writer.write(head + body)
        await writer.drain()

    async def http_handler(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        # 请求解析限定 Content-Length 与超时，避免离线 mock 被不完整请求长时间挂住。
        try:
            line = (await asyncio.wait_for(reader.readline(), self.cfg.timeout)).decode("ascii").strip()
            method, path, _ = line.split(" ", 2)
            headers: dict[str, str] = {}
            while True:
                h = (await asyncio.wait_for(reader.readline(), self.cfg.timeout)).decode("ascii")
                if h in ("\r\n", "\n", ""):
                    break
                k, _, v = h.partition(":")
                headers[k.strip().lower()] = v.strip()
            length = int(headers.get("content-length", "0"))
            body = await asyncio.wait_for(reader.readexactly(length), self.cfg.timeout) if length else b""
            emit_log("DEBUG", "mock.request", 0, f"{method} {sanitize_url(path)}", self.cfg,
                     bytes_count=len(body), remote_addr="127.0.0.1")
            # webhook 路径自带令牌，不走 Authorization 头；其余路由均要求 Bot 鉴权。
            is_webhook = path.startswith(f"/api/webhooks/{self.cfg.webhook_id}/")
            if is_webhook:
                token_in_path = path.split("/")[-1].split("?")[0]
                if token_in_path != self.cfg.webhook_token:
                    await self._send_json(writer, 401, {"message": "Invalid Webhook Token"})
                    return
            elif headers.get("authorization") != f"Bot {self.cfg.bot_token}":
                await self._send_json(writer, 401, {"message": "401: Unauthorized"})
                return
            await self._route(method, path, body, writer)
        except (ValueError, KeyError, asyncio.IncompleteReadError, asyncio.TimeoutError, UnicodeDecodeError):
            await self._send_json(writer, 400, {"message": "malformed mock request"})
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    async def _route(self, method: str, path: str, body: bytes,
                     writer: asyncio.StreamWriter) -> None:
        # 按清单路径逐条分派；query 参数只解析 after/limit/wait，不记录令牌。
        base, _, query = path.partition("?")
        qs = parse_qs(query)
        if method == "GET" and base == "/v10/gateway/bot":
            if self.cfg.inject == "429":
                await self._send_json(writer, 429, {"message": "rate limited", "retry_after": 1})
            else:
                await self._send_json(writer, 200, {"url": f"ws://127.0.0.1:{self.ws_port}/gateway",
                                                    "shards": 1})
        elif method == "POST" and base == f"/api/v10/channels/{self.cfg.channel_id}/messages":
            try:
                data = json.loads(body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                await self._send_json(writer, 400, {"message": "invalid JSON body"})
                return
            if not isinstance(data, dict) or not isinstance(data.get("content"), str) or \
                    not isinstance(data.get("message_reference"), dict):
                await self._send_json(writer, 400, {"message": "content and message_reference required"})
                return
            msg = {"id": self._new_id(), "guild_id": self.cfg.guild_id,
                   "channel_id": self.cfg.channel_id, "content": data["content"],
                   "message_reference": data["message_reference"],
                   "author": {"id": "100000000000000099", "bot": True}}
            self.messages.append(msg)
            await self._send_json(writer, 200, msg)
        elif method == "GET" and base == f"/api/v10/channels/{self.cfg.channel_id}/messages":
            after = int(qs.get("after", ["0"])[0])
            limit = min(max(int(qs.get("limit", ["100"])[0]), 1), 100)
            found = [m for m in self.messages if m["channel_id"] == self.cfg.channel_id and int(m["id"]) > after]
            # Discord 按时间倒序返回，这里保持同序，由客户端升序处理并推进游标。
            found.sort(key=lambda m: int(m["id"]), reverse=True)
            await self._send_json(writer, 200, found[:limit])
        elif method == "POST" and base.startswith(f"/api/webhooks/{self.cfg.webhook_id}/"):
            try:
                data = json.loads(body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                await self._send_json(writer, 400, {"message": "invalid JSON body"})
                return
            msg = {"id": self._new_id(), "guild_id": self.cfg.guild_id,
                   "channel_id": self.cfg.channel_id, "content": data.get("content", ""),
                   "webhook_id": self.cfg.webhook_id,
                   "author": {"id": "100000000000000098", "bot": True}}
            self.messages.append(msg)
            await self._send_json(writer, 200, msg)
        else:
            await self._send_json(writer, 404, {"message": "Unknown Route"})

    async def ws_handler(self, ws: Any) -> None:
        # 网关握手：先发 Hello(op 10)，再按 Identify/Resume 发 READY/RESUMED 或 Invalid Session。
        websockets = sys.modules["websockets"]
        pushed_task = False
        try:
            await ws.send(encode_frame(OP_HELLO, {"heartbeat_interval": DEFAULT_HEARTBEAT_MS}))
            async for raw in ws:
                frame = decode_frame(raw)
                op = frame["op"]
                data = frame.get("d")
                if op == OP_IDENTIFY:
                    if not isinstance(data, dict) or data.get("intents") != ALLOWED_INTENTS:
                        await ws.close(4013, "invalid intents")
                        return
                    if self.cfg.inject == "4004":
                        await ws.close(4004, "authentication failed")
                        return
                    if self.cfg.inject == "4014":
                        await ws.close(4014, "privileged intents required")
                        return
                    await ws.send(encode_frame(OP_DISPATCH, {
                        "session_id": "cskf-lab-session-1",
                        "user": {"id": "100000000000000099", "bot": True},
                    }, seq=1, event="READY"))
                    # READY 后推送一条预置合法任务，让网关分支在靶场中真实触发过滤与回复。
                    task = dict(self.messages[0])
                    await ws.send(encode_frame(OP_DISPATCH, task, seq=2, event="MESSAGE_CREATE"))
                    pushed_task = True
                elif op == OP_HEARTBEAT:
                    if self.cfg.inject == "disconnect":
                        await ws.close(4009, "session timeout")
                        return
                    await ws.send(encode_frame(OP_HEARTBEAT_ACK))
                elif op == OP_RESUME:
                    if self.cfg.inject == "invalid_session":
                        await ws.send(encode_frame(OP_INVALID_SESSION, False))
                    else:
                        await ws.send(encode_frame(OP_DISPATCH, {}, seq=2, event="RESUMED"))
                        if not pushed_task:
                            await ws.send(encode_frame(OP_DISPATCH, dict(self.messages[0]),
                                                       seq=3, event="MESSAGE_CREATE"))
                            pushed_task = True
        except websockets.exceptions.ConnectionClosed:
            return

    async def start(self) -> None:
        # 延迟导入 websockets：--selftest 不依赖第三方包；绑定地址固定 127.0.0.1。
        import websockets
        sys.modules["websockets"] = websockets
        self.http_server = await asyncio.start_server(self.http_handler, "127.0.0.1", self.http_port)
        self.ws_server = await websockets.serve(self.ws_handler, "127.0.0.1", self.ws_port,
                                                max_size=MAX_FRAME_BYTES)
        emit_log("INFO", "mock.start", 0,
                 f"loopback mock listening on 127.0.0.1:{self.http_port} and 127.0.0.1:{self.ws_port}",
                 self.cfg, remote_addr=f"127.0.0.1:{self.http_port}")

    async def stop(self) -> None:
        if self.http_server:
            self.http_server.close()
            await self.http_server.wait_closed()
        if self.ws_server:
            self.ws_server.close()
            await self.ws_server.wait_closed()
```
条件：见卡头前提；`--run` 需 `websockets>=12.0,<16` 且端口 `<LOCAL_PORT>` 与 `<LOCAL_PORT>+1` 未被占用；`--selftest` 不实例化本类。
检测/噪声：本机回环端口监听与 HTTP/WS 报文是本段主要可观测行为；`mock.request` 只记脱敏后的路径与字节数，不记 `Authorization` 头或 webhook 令牌段。

### 6. 网关地址获取、Hello 与 Identify/Heartbeat 握手

本段把网关建链拆成三个函数：`fetch_gateway_url` 用 `Authorization: Bot <BOT_TOKEN>` 调 `GET /v10/gateway/bot` 并校验返回的 WS 地址仍为回环/`.test`；`gateway_handshake` 收 `Hello`(op 10)、按是否有 `session_id`/`seq` 决定发 `Resume`(op 6) 或 `Identify`(op 2)；`gateway_event_loop` 在单接收循环中按 `heartbeat_interval` 发 `Heartbeat`(op 1) 并核对 `Heartbeat ACK`(op 11)。

```python
# discord_gateway_lab.py 第 6/11 段：网关地址获取、Hello 与 Identify/Heartbeat 握手
# fetch_gateway_url：GET <DISCORD_API_BASE>/v10/gateway/bot，返回仅允许回环/测试域的 WS 地址。
async def fetch_gateway_url(cfg: Config, state: SessionState, rest: Any) -> str:
    url = cfg.discord_api_base + "/v10/gateway/bot"
    started = time.monotonic()
    resp = await rest.get(url, headers={"Authorization": f"Bot {cfg.bot_token}"}, timeout=cfg.timeout)
    elapsed = int((time.monotonic() - started) * 1000)
    emit_log("DEBUG", "gateway.url", 0 if resp.status_code == 200 else http_error_kind(resp.status_code)[1],
             f"GET /v10/gateway/bot -> HTTP {resp.status_code}", cfg, state=state,
             duration_ms=elapsed, remote_addr=f"127.0.0.1:{cfg.local_port}")
    if resp.status_code != 200:
        short, code, reason = http_error_kind(resp.status_code, resp.text)
        raise CardError(code, short, reason)
    try:
        payload = resp.json()
        ws_url = payload["url"] if isinstance(payload, dict) else None
    except ValueError:
        raise CardError(EXIT_VERIFY, "E_JSON", "gateway/bot response is not JSON") from None
    if not isinstance(ws_url, str) or not ws_url.startswith(("ws://", "wss://")):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "gateway/bot response missing ws(s) url")
    host = urlparse(ws_url).hostname or ""
    # 与配置基址同样的离线边界：拒绝服务端返回指向外部主机的网关地址。
    if not LAB_HOST_RE.fullmatch(host):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "gateway url host is outside loopback/*.test")
    emit_log("INFO", "gateway.url", 0, f"gateway endpoint {sanitize_url(ws_url)}", cfg, state=state)
    return ws_url


# gateway_handshake：收 Hello(op 10)，记录 heartbeat_interval，再决定 Resume(op 6) 或 Identify(op 2)。
async def gateway_handshake(cfg: Config, state: SessionState, ws: Any) -> None:
    raw = await asyncio.wait_for(ws.recv(), cfg.timeout)
    hello = decode_frame(raw)
    if hello["op"] != OP_HELLO or not isinstance(hello["d"], dict):
        raise CardError(EXIT_VERIFY, "E_VERIFY", "first gateway frame is not Hello(op 10)")
    interval = hello["d"].get("heartbeat_interval")
    if isinstance(interval, bool) or not isinstance(interval, int) or not 1000 <= interval <= 600000:
        raise CardError(EXIT_VERIFY, "E_VERIFY", "heartbeat_interval out of range")
    state.heartbeat_ms = interval
    state.last_ack = time.monotonic()
    emit_log("INFO", "gateway.hello", 0, f"Hello(op 10): heartbeat_interval={interval}ms", cfg, state=state)
    # 断线后保留 session_id 与 seq 时优先 Resume；Invalid Session 会由调用方清空后再 Identify。
    if state.session_id and state.seq is not None:
        await ws.send(resume_frame(cfg, state))
        state.resume_count += 1
        emit_log("INFO", "gateway.resume", 0, "Resume(op 6) sent with saved session_id and seq", cfg, state=state)
    else:
        await ws.send(identify_frame(cfg))
        state.identify_count += 1
        emit_log("INFO", "gateway.identify", 0,
                 f"Identify(op 2) sent: intents={ALLOWED_INTENTS} ({describe_intents(ALLOWED_INTENTS)})",
                 cfg, state=state)


# gateway_event_loop：单循环收帧并按心跳间隔发 Heartbeat(op 1)；返回 "reconnect" 表示需要重连。
# dispatch 交给 handle_message_create（第 7 段）；op 9 与 op 7 分别按 Invalid Session 与重连处理。
async def gateway_event_loop(cfg: Config, state: SessionState, ws: Any,
                             rest: Any, max_dispatches: int) -> str:
    handled = 0
    while handled < max_dispatches:
        try:
            raw = await asyncio.wait_for(ws.recv(), state.heartbeat_ms / 1000.0)
        except asyncio.TimeoutError:
            # 超过 heartbeat_interval 未收到任何帧：主动发 op 1 并等待 ACK。
            await ws.send(heartbeat_frame(state.seq))
            emit_log("DEBUG", "gateway.heartbeat", 0, f"Heartbeat(op 1) sent with seq={state.seq}", cfg, state=state)
            ack = await asyncio.wait_for(ws.recv(), cfg.timeout)
            ack_frame = decode_frame(ack)
            if ack_frame["op"] != OP_HEARTBEAT_ACK:
                raise CardError(EXIT_VERIFY, "E_VERIFY", "expected Heartbeat ACK(op 11)")
            state.last_ack = time.monotonic()
            emit_log("DEBUG", "gateway.ack", 0, "Heartbeat ACK(op 11) received", cfg, state=state)
            continue
        frame = decode_frame(raw)
        op = frame["op"]
        if op == OP_HEARTBEAT_ACK:
            # ACK 只更新时间戳；心跳超时由 wait_for 的异常路径判定。
            state.last_ack = time.monotonic()
            emit_log("DEBUG", "gateway.ack", 0, "Heartbeat ACK(op 11) received", cfg, state=state)
        elif op == OP_HEARTBEAT:
            await ws.send(heartbeat_frame(state.seq))
        elif op == OP_DISPATCH:
            handled += 1
            if frame.get("s") is not None:
                state.seq = frame["s"]
            event, data = frame.get("t") or "", frame.get("d")
            if event == "READY" and isinstance(data, dict):
                # READY 提供 session_id 与自身 user.id，是后续 Resume 与自身过滤的前提。
                state.session_id = str(data.get("session_id", ""))
                state.self_user_id = str((data.get("user") or {}).get("id", ""))
                emit_log("INFO", "gateway.ready", 0,
                         f"READY: intents={ALLOWED_INTENTS} heartbeat_ms={state.heartbeat_ms}", cfg, state=state)
            elif event == "RESUMED":
                emit_log("INFO", "gateway.resumed", 0, "RESUMED: session restored", cfg, state=state)
            elif event == "MESSAGE_CREATE" and isinstance(data, dict):
                await handle_message_create(cfg, state, rest, data)
        elif op == OP_INVALID_SESSION:
            # op 9：d=false 必须清空会话并重新 Identify；d=true 允许直接 Resume。
            resumable = frame.get("d") is True
            state.invalid_session_count += 1
            emit_log("WARN", "gateway.invalid_session", 0,
                     f"Invalid Session(op 9): resumable={resumable}", cfg, state=state)
            if not resumable:
                state.session_id, state.seq = "", None
            return "reconnect"
        elif op == OP_RECONNECT:
            emit_log("WARN", "gateway.reconnect", 0, "Reconnect(op 7) received", cfg, state=state)
            return "reconnect"
    return "done"
```
条件：见卡头前提；`rest` 需提供异步 `get`/`post` 接口（实时模式由 `httpx.AsyncClient` 提供）；心跳超时按 `heartbeat_interval` 加单次 `timeout` 判定。
检测/噪声：出站 443 上出现长连接 WSS、约 41 秒周期 op 1/op 11 与 `GET /v10/gateway/bot`；`gateway.identify` 只记 intents 位掩码，不记 token。

### 7. MESSAGE_CREATE 过滤与 message_reference 回复

本段实现入站任务处理与 REST 回复：`handle_message_create` 对 `MESSAGE_CREATE` 做五重过滤，记录任务正文长度与 SHA-256 摘要而不落明文；`post_channel_message` 以 `POST <DISCORD_API_BASE>/api/v10/channels/<CHANNEL_ID>/messages` 发送带 `message_reference` 的回复，并在 429 时按 `retry_after` 最多重试一次。

```python
# discord_gateway_lab.py 第 7/11 段：MESSAGE_CREATE 过滤与 message_reference 回复
# post_channel_message：带 message_reference 回复指定消息；429 退避重试一次，其余错误按 D02 映射抛出。
async def post_channel_message(cfg: Config, state: SessionState, rest: Any,
                               content: str, message_reference: str) -> dict[str, Any]:
    url = f"{cfg.discord_api_base}/api/v10/channels/{cfg.channel_id}/messages"
    body = {
        "content": content,
        "message_reference": {"message_id": str(message_reference), "fail_if_not_exists": False},
        "allowed_mentions": {"parse": []},
    }
    headers = {"Authorization": f"Bot {cfg.bot_token}", "Content-Type": "application/json"}
    for attempt in range(2):
        started = time.monotonic()
        resp = await rest.post(url, headers=headers, json=body, timeout=cfg.timeout)
        elapsed = int((time.monotonic() - started) * 1000)
        emit_log("DEBUG", "reply.sent",
                 0 if resp.status_code == 200 else http_error_kind(resp.status_code)[1],
                 f"POST /api/v10/channels/{cfg.channel_id}/messages -> HTTP {resp.status_code}",
                 cfg, state=state, bytes_count=len(json.dumps(body).encode("utf-8")), duration_ms=elapsed)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code == 429 and attempt == 0:
            # 只重试一次，避免限流风暴；退避优先取服务端 retry_after，封顶 300 秒。
            delay = retry_after_seconds(resp.text)
            emit_log("WARN", "reply.sent", EXIT_NET, f"HTTP 429 on reply; retry in {delay:.1f}s",
                     cfg, state=state, err="E_RATE_LIMIT: channel post throttled")
            await asyncio.sleep(delay)
            continue
        short, code, reason = http_error_kind(resp.status_code, resp.text)
        raise CardError(code, short, reason)
    raise CardError(EXIT_NET, "E_RATE_LIMIT", "channel reply still rate limited after retry")


# handle_message_create：落实五重过滤并回执任务摘要；只记录长度与摘要，不执行任务正文。
async def handle_message_create(cfg: Config, state: SessionState,
                                rest: Any, data: dict[str, Any]) -> None:
    reason = should_handle_message(data, cfg, state)
    if reason:
        emit_log("DEBUG", "task.ignored", 0,
                 f"MESSAGE_CREATE ignored: {reason} id={data.get('id', '')}", cfg, state=state)
        return
    msg_id = str(data["id"])
    content = data["content"]
    # 先登记已处理 ID 再发回复，避免同一消息在重放帧中触发两次动作。
    state.handled_ids.add(msg_id)
    _, body_len, digest = task_digest(content, cfg.task_prefix)
    state.tasks_seen += 1
    emit_log("INFO", "task.recv", 0,
             f"MESSAGE_CREATE accepted: len={body_len} sha256_prefix={digest} id={msg_id}",
             cfg, state=state, bytes_count=body_len)
    reply = f"{cfg.task_prefix}ack rc=0 sha256={digest} len={body_len}"
    if len(reply) > MAX_MESSAGE_CHARS:
        reply = reply[:MAX_MESSAGE_CHARS]
    await post_channel_message(cfg, state, rest, reply, msg_id)
    state.replies_sent += 1
```
条件：见卡头前提；`post_channel_message` 要求 bot 在目标频道具备 Send Messages 权限，且 `message_reference` 指向的消息 ID 对服务端可见。
检测/噪声：REST `POST .../channels/<CHANNEL_ID>/messages` 出现在 443 出站流量与测试服务器审计日志中；回复含 `message_reference` 字段与 `allowed_mentions.parse=[]`，日志只记摘要与字节数。

### 8. Resume、Invalid Session 与关闭码重连循环

本段把网关的连接生命周期收束到 `run_bot_gateway`：捕获 `ConnectionClosed` 后按关闭码分类，`4014`/`4004` 等致命码直接按 `E_PERM`/`E_AUTH` 停止；可恢复断线保留 `session_id`/`seq` 并在下次握手发 `Resume`(op 6)，`4007`/`4009` 与 `Invalid Session`(op 9 `d=false`) 才清空会话重新 `Identify`。

```python
# discord_gateway_lab.py 第 8/11 段：Resume、Invalid Session 与关闭码重连循环
# run_bot_gateway：按最多 3 次重连执行握手与事件循环，保存/清空会话取决于关闭码与 op 9。
async def run_bot_gateway(cfg: Config, state: SessionState, rest: Any, ws_url: str) -> None:
    import websockets
    from websockets.exceptions import ConnectionClosed
    max_reconnects = 3
    for attempt in range(max_reconnects + 1):
        try:
            async with websockets.connect(ws_url, max_size=MAX_FRAME_BYTES,
                                          open_timeout=cfg.timeout) as ws:
                emit_log("INFO", "gateway.connect", 0,
                         f"WSS connected to {sanitize_url(ws_url)}", cfg, state=state)
                await gateway_handshake(cfg, state, ws)
                outcome = await gateway_event_loop(cfg, state, ws, rest,
                                                   max_dispatches=max(cfg.rounds + 1, 2))
            if outcome == "done":
                return
            # op 7 或 op 9 返回后进入下一轮；会话是否保留已由 Invalid Session 分支决定。
            state.reconnect_count += 1
            if attempt >= max_reconnects:
                raise CardError(EXIT_NET, "E_NET", "gateway reconnect attempts exhausted")
            await asyncio.sleep(min(2 ** attempt, 8) * 0.5)
        except ConnectionClosed as exc:
            code = exc.rcvd.code if exc.rcvd is not None else 1006
            short, err_code, reason = close_error_kind(code)
            emit_log("ERROR", "gateway.close", err_code,
                     f"gateway closed: code={code} {reason}", cfg, state=state,
                     err=f"{short}: code={code}")
            # 4014(特权 intent 未授权)、4004(token 失效)、4010-4013 属配置/鉴权错误，不重试。
            if code in (4004, 4014, 4013, 4010, 4011, 4012):
                raise CardError(err_code, short, reason) from None
            # 4007 无效 seq 与 4009 会话超时必须清空会话，下一轮重新 Identify。
            if code in (4007, 4009):
                state.session_id, state.seq = "", None
            state.reconnect_count += 1
            if attempt >= max_reconnects:
                raise CardError(EXIT_NET, "E_NET", "gateway reconnect attempts exhausted") from None
            await asyncio.sleep(min(2 ** attempt, 8) * 0.5)
        except (OSError, asyncio.TimeoutError) as exc:
            # 本地 mock 拒连、DNS/回环异常或握手超时按网络/超时类退出，不吞错返回 0。
            short = "E_TIMEOUT" if isinstance(exc, asyncio.TimeoutError) else "E_NET"
            emit_log("ERROR", "gateway.close", EXIT_NET,
                     f"gateway transport failure: {short}", cfg, state=state, err=short)
            raise CardError(EXIT_NET, short, f"gateway transport failure: {short}") from None
```
条件：见卡头前提；本段需本地 mock 网关可连；`4014` 分支要求在测试应用后台关闭特权 `MESSAGE_CONTENT` intent 时触发，`4004` 由 `<BOT_TOKEN>` 失效触发。
检测/噪声：WSS 连接建立/断开、约 41 秒心跳与重连序列是本段主观测点；重连时若会话有效可见 op 6 `Resume`，`Invalid Session` 或 `4007`/`4009` 后可见 op 2 `Identify`。

### 9. Webhook 出站与 REST 轮询入站

本段实现清单的 Webhook 分支与补收轮询：`post_webhook_result` 只向 `POST .../api/webhooks/<WEBHOOK_ID>/<WEBHOOK_TOKEN>?wait=true` 回传结果（不带 `Authorization` 头、不收任务）；`poll_channel_messages` 用 `GET .../channels/<CHANNEL_ID>/messages?after=<LAST_MESSAGE_ID>&limit=100` 拉回倒序消息，按 ID 升序处理后推进 `<LAST_MESSAGE_ID>` 游标，并用 Webhook 发送回执；`run_lab` 负责在 `--run` 下启动 mock、按 `--mode` 分派并在结束时清理。

```python
# discord_gateway_lab.py 第 9/11 段：Webhook 出站、REST 轮询入站与实时模式编排
# post_webhook_result：仅做结果出站，URL 含令牌故日志用 sanitize_url 脱敏；429 退避重试一次。
async def post_webhook_result(cfg: Config, state: SessionState, rest: Any,
                              content: str) -> dict[str, Any]:
    url = (f"{cfg.discord_api_base}/api/webhooks/{cfg.webhook_id}/"
           f"{cfg.webhook_token}?wait=true")
    body = {"content": content, "username": "cskf-lab-bot",
            "allowed_mentions": {"parse": []}}
    for attempt in range(2):
        started = time.monotonic()
        resp = await rest.post(url, headers={"Content-Type": "application/json"},
                               json=body, timeout=cfg.timeout)
        elapsed = int((time.monotonic() - started) * 1000)
        emit_log("DEBUG", "webhook.sent", 0 if resp.status_code == 200 else http_error_kind(resp.status_code)[1],
                 f"POST {sanitize_url(url)}?wait=true -> HTTP {resp.status_code}",
                 cfg, state=state, bytes_count=len(json.dumps(body).encode("utf-8")), duration_ms=elapsed)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code == 429 and attempt == 0:
            # 写入类请求仅在 429 重试一次，网络超时与 5xx 不重发，防止重复结果消息。
            delay = retry_after_seconds(resp.text)
            emit_log("WARN", "webhook.sent", EXIT_NET, f"HTTP 429 on webhook; retry in {delay:.1f}s",
                     cfg, state=state, err="E_RATE_LIMIT: webhook throttled")
            await asyncio.sleep(delay)
            continue
        short, code, reason = http_error_kind(resp.status_code, resp.text)
        raise CardError(code, short, reason)
    raise CardError(EXIT_NET, "E_RATE_LIMIT", "webhook still rate limited after retry")


# poll_channel_messages：按 after/limit 轮询历史消息，推进游标并把通过过滤的任务经 Webhook 回传。
async def poll_channel_messages(cfg: Config, state: SessionState, rest: Any) -> None:
    for round_idx in range(cfg.rounds):
        url = (f"{cfg.discord_api_base}/api/v10/channels/{cfg.channel_id}/messages"
               f"?after={cfg.last_message_id}&limit=100")
        resp = await rest.get(url, headers={"Authorization": f"Bot {cfg.bot_token}"},
                              timeout=cfg.timeout)
        emit_log("DEBUG", "poll.get", 0 if resp.status_code == 200 else http_error_kind(resp.status_code)[1],
                 f"GET /api/v10/channels/{cfg.channel_id}/messages?after={cfg.last_message_id}&limit=100 "
                 f"-> HTTP {resp.status_code}", cfg, state=state)
        if resp.status_code != 200:
            short, code, reason = http_error_kind(resp.status_code, resp.text)
            raise CardError(code, short, reason)
        try:
            messages = resp.json()
        except ValueError:
            raise CardError(EXIT_VERIFY, "E_JSON", "poll response is not JSON") from None
        if not isinstance(messages, list):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "poll response must be a JSON array")
        # Discord 返回倒序列表，按雪花 ID 升序处理保证任务顺序与游标推进一致。
        messages.sort(key=lambda m: int(m["id"]) if str(m.get("id", "")).isdigit() else 0)
        for msg in messages:
            if not isinstance(msg, dict) or not str(msg.get("id", "")).isdigit():
                continue
            reason = should_handle_message(msg, cfg, state)
            if reason:
                emit_log("DEBUG", "task.ignored", 0, f"poll ignored: {reason}", cfg, state=state)
                continue
            state.handled_ids.add(str(msg["id"]))
            _, body_len, digest = task_digest(msg["content"], cfg.task_prefix)
            state.tasks_seen += 1
            emit_log("INFO", "task.recv", 0,
                     f"poll accepted: len={body_len} sha256_prefix={digest} id={msg['id']}",
                     cfg, state=state, bytes_count=body_len)
            await post_webhook_result(cfg, state, rest,
                                      f"{cfg.task_prefix}result rc=0 sha256={digest}")
            state.replies_sent += 1
        # 游标只向更大 ID 推进，即使本批全部被过滤也要跳过，避免下一轮重复读取。
        ids = [int(m["id"]) for m in messages if isinstance(m, dict) and str(m.get("id", "")).isdigit()]
        if ids:
            cfg.last_message_id = state.last_message_id = str(max(int(cfg.last_message_id), max(ids)))
            emit_log("INFO", "poll.cursor", 0, f"last_message_id={cfg.last_message_id}", cfg, state=state)
        if round_idx + 1 < cfg.rounds:
            await asyncio.sleep(cfg.poll_interval)


# run_lab：在 127.0.0.1 启动 mock 与 httpx 客户端，按 --mode 执行分支并输出 lab.summary。
async def run_lab(cfg: Config, state: SessionState) -> None:
    import httpx
    mock = LabMock(cfg)
    await mock.start()
    rest = httpx.AsyncClient(trust_env=False)
    try:
        if cfg.mode == "bot_gateway":
            ws_url = await fetch_gateway_url(cfg, state, rest)
            await run_bot_gateway(cfg, state, rest, ws_url)
        elif cfg.mode == "webhook":
            await post_webhook_result(cfg, state, rest, f"{cfg.task_prefix}ack rc=0")
        elif cfg.mode == "poll":
            await poll_channel_messages(cfg, state, rest)
        else:
            ws_url = await fetch_gateway_url(cfg, state, rest)
            await run_bot_gateway(cfg, state, rest, ws_url)
            await poll_channel_messages(cfg, state, rest)
            await post_webhook_result(cfg, state, rest, f"{cfg.task_prefix}ack rc=0")
        emit_log("INFO", "lab.summary", 0,
                 f"done: tasks_seen={state.tasks_seen} replies_sent={state.replies_sent} "
                 f"identify={state.identify_count} resume={state.resume_count}", cfg, state=state)
    finally:
        await rest.aclose()
        await mock.stop()
```
条件：见卡头前提；`--run` 需在隔离靶场安装 `httpx>=0.27`、`websockets>=12.0,<16`，且 `<LOCAL_PORT>` 与 `<LOCAL_PORT>+1` 可用；`trust_env=False` 避免读取本机代理环境变量把回环流量转出。
检测/噪声：REST 可见 `GET .../messages?after=...&limit=100`、`POST .../channels/<CHANNEL_ID>/messages` 与 `POST .../api/webhooks/<ID>/<TOKEN>?wait=true`；Webhook 路径中的令牌段在日志中被替换为 `***`。

### 10. 离线自检：内存 REST 与网关状态机

本段提供不依赖第三方包与套接字的 `FakeResponse`、`MemoryRest`、`MemoryGateway` 与 `selftest_async`：在内存中逐项验证 `/v10/gateway/bot`、Hello/Identify(intents=34281)、READY、MESSAGE_CREATE 五重过滤、`message_reference` 回复、心跳 ACK、Resume(op 6)、Invalid Session(op 9)、Webhook `?wait=true` 与 `after/limit` 轮询游标，并断言 4014/4004/401/403/429 分类与日志脱敏。

```python
# discord_gateway_lab.py 第 10/11 段：离线自检（内存 REST 与网关状态机）
class FakeResponse:
    """内存 HTTP 响应，提供与 httpx.Response 同名的 status_code/text/json 接口。"""

    def __init__(self, status_code: int, obj: Any):
        self.status_code = status_code
        self._text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))

    @property
    def text(self) -> str:
        return self._text

    def json(self) -> Any:
        return json.loads(self._text)


class MemoryRest:
    """纯内存 REST 桩：复现清单路径与 Bot/Webhook 鉴权，记录请求用于断言，不发任何网络请求。"""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.next_id = 300000000000000001
        self.messages: list[dict[str, Any]] = []
        self.requests: list[tuple[str, str, int]] = []
        self.webhook_calls = 0
        self.sent_replies: list[dict[str, Any]] = []
        self._seed()

    def _new_id(self) -> str:
        self.next_id += 1
        return str(self.next_id)

    def _seed(self) -> None:
        # 预置合法任务、其他 bot 消息、错频道消息，与 mock 服务保持同一过滤覆盖面。
        for cid, author, suffix in (
            (self.cfg.channel_id, {"id": "100000000000000042", "bot": False}, "ping"),
            (self.cfg.channel_id, {"id": "100000000000000043", "bot": True}, "from-bot"),
            ("100000000000000099", {"id": "100000000000000044", "bot": False}, "wrong-channel"),
        ):
            self.messages.append({"id": self._new_id(), "guild_id": self.cfg.guild_id,
                                  "channel_id": cid, "author": author,
                                  "content": self.cfg.task_prefix + suffix})

    def _record(self, method: str, url: str, status: int) -> None:
        self.requests.append((method, sanitize_url(url), status))

    async def get(self, url: str, headers: dict[str, str] | None = None,
                  timeout: int = 10) -> FakeResponse:
        headers = headers or {}
        base, _, query = url.partition("?")
        qs = parse_qs(query)
        if headers.get("Authorization") != f"Bot {self.cfg.bot_token}":
            resp = FakeResponse(401, {"message": "Unauthorized"})
        elif base == f"{self.cfg.discord_api_base}/v10/gateway/bot":
            resp = FakeResponse(200, {"url": "ws://127.0.0.1:8081/gateway", "shards": 1})
        elif base == f"{self.cfg.discord_api_base}/api/v10/channels/{self.cfg.channel_id}/messages":
            after = int(qs.get("after", ["0"])[0])
            limit = min(max(int(qs.get("limit", ["100"])[0]), 1), 100)
            found = [m for m in self.messages if m["channel_id"] == self.cfg.channel_id
                     and int(m["id"]) > after]
            found.sort(key=lambda m: int(m["id"]), reverse=True)
            resp = FakeResponse(200, found[:limit])
        else:
            resp = FakeResponse(404, {"message": "Unknown Route"})
        self._record("GET", url, resp.status_code)
        return resp

    async def post(self, url: str, headers: dict[str, str] | None = None,
                   json: dict[str, Any] | None = None, timeout: int = 10) -> FakeResponse:
        headers = headers or {}
        body = json or {}
        base, _, query = url.partition("?")
        prefix = f"{self.cfg.discord_api_base}/api/webhooks/{self.cfg.webhook_id}/"
        if base.startswith(prefix):
            # Webhook 路径自带令牌，若误带 Authorization 头则按 400 拒绝。
            if "Authorization" in headers:
                resp = FakeResponse(400, {"message": "webhook must not send Authorization header"})
            else:
                token = base[len(prefix):]
                if token != self.cfg.webhook_token or "wait=true" not in query:
                    resp = FakeResponse(401, {"message": "Invalid Webhook Token"})
                else:
                    self.webhook_calls += 1
                    resp = FakeResponse(200, {"id": self._new_id(), "content": body.get("content", "")})
        elif base == f"{self.cfg.discord_api_base}/api/v10/channels/{self.cfg.channel_id}/messages":
            # 频道发消息走 Bot 鉴权，缺少或错误令牌返回 401。
            if headers.get("Authorization") != f"Bot {self.cfg.bot_token}":
                resp = FakeResponse(401, {"message": "Unauthorized"})
            elif isinstance(body.get("content"), str) and isinstance(body.get("message_reference"), dict):
                self.sent_replies.append(body)
                resp = FakeResponse(200, {"id": self._new_id(), **body})
            else:
                resp = FakeResponse(400, {"message": "content and message_reference required"})
        else:
            resp = FakeResponse(404, {"message": "Unknown Route"})
        self._record("POST", url, resp.status_code)
        return resp


class MemoryGateway:
    """内存 WebSocket 桩：记录发送帧，从 inbound 队列读取接收帧，close 仅记录关闭码。"""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.inbound: asyncio.Queue[str] = asyncio.Queue()
        self.closed_code: int | None = None

    async def send(self, raw: str) -> None:
        self.sent.append(decode_frame(raw))

    async def recv(self) -> str:
        return await self.inbound.get()

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed_code = code


# selftest_async：串行验证两条分支与错误码口径，全部通过才向 stdout 输出 self-check ok。
async def selftest_async(cfg: Config, state: SessionState) -> None:
    # 1) 网关地址与 Hello/Identify：核对 intents 恰好为 34281 且 token 只进帧不进日志。
    rest = MemoryRest(cfg)
    ws_url = await fetch_gateway_url(cfg, state, rest)
    assert ws_url == "ws://127.0.0.1:8081/gateway"
    gw = MemoryGateway()
    gw.inbound.put_nowait(encode_frame(OP_HELLO, {"heartbeat_interval": DEFAULT_HEARTBEAT_MS}))
    await gateway_handshake(cfg, state, gw)
    assert gw.sent[-1]["op"] == OP_IDENTIFY
    assert gw.sent[-1]["d"]["intents"] == ALLOWED_INTENTS == 34281
    assert gw.sent[-1]["d"]["token"] == cfg.bot_token

    # 2) READY 与 MESSAGE_CREATE 五重过滤：仅一条合法任务触发 message_reference 回复。
    gw.inbound.put_nowait(encode_frame(OP_DISPATCH, {
        "session_id": "cskf-lab-session-1", "user": {"id": "100000000000000099", "bot": True},
    }, seq=1, event="READY"))
    assert await gateway_event_loop(cfg, state, gw, rest, max_dispatches=1) == "done"
    assert state.session_id == "cskf-lab-session-1" and state.seq == 1
    gw.inbound.put_nowait(encode_frame(OP_DISPATCH, {
        "id": "400000000000000001", "guild_id": cfg.guild_id, "channel_id": cfg.channel_id,
        "author": {"id": "100000000000000042", "bot": False},
        "content": cfg.task_prefix + "ping",
    }, seq=2, event="MESSAGE_CREATE"))
    gw.inbound.put_nowait(encode_frame(OP_DISPATCH, {
        "id": "400000000000000002", "guild_id": cfg.guild_id, "channel_id": cfg.channel_id,
        "author": {"id": "100000000000000099", "bot": True},
        "content": cfg.task_prefix + "self",
    }, seq=3, event="MESSAGE_CREATE"))
    gw.inbound.put_nowait(encode_frame(OP_DISPATCH, {
        "id": "400000000000000003", "guild_id": cfg.guild_id, "channel_id": "100000000000000099",
        "author": {"id": "100000000000000044", "bot": False},
        "content": cfg.task_prefix + "wrong",
    }, seq=4, event="MESSAGE_CREATE"))
    assert await gateway_event_loop(cfg, state, gw, rest, max_dispatches=3) == "done"
    assert state.tasks_seen == 1 and state.replies_sent == 1
    assert rest.sent_replies[0]["message_reference"]["message_id"] == "400000000000000001"

    # 3) 心跳与 Resume：服务端 op 1 触发客户端 op 1(seq 回传)，op 11 更新 ACK，再验证 op 6 恢复。
    gw.inbound.put_nowait(encode_frame(OP_HEARTBEAT))
    gw.inbound.put_nowait(encode_frame(OP_HEARTBEAT_ACK))
    gw.inbound.put_nowait(encode_frame(OP_DISPATCH, {
        "session_id": "cskf-lab-session-1", "user": {"id": "100000000000000099", "bot": True},
    }, seq=5, event="READY"))
    assert await gateway_event_loop(cfg, state, gw, rest, max_dispatches=1) == "done"
    assert any(f["op"] == OP_HEARTBEAT and f["d"] == 4 for f in gw.sent)
    await gateway_handshake(cfg, state, gw)
    assert gw.sent[-1]["op"] == OP_RESUME
    assert gw.sent[-1]["d"]["session_id"] == state.session_id and gw.sent[-1]["d"]["seq"] == state.seq

    # 4) Invalid Session 与错误码分类：op 9(d=false) 清空会话；4014/4004/401/403/429 逐项核对。
    gw.inbound.put_nowait(encode_frame(OP_INVALID_SESSION, False))
    assert await gateway_event_loop(cfg, state, gw, rest, max_dispatches=1) == "reconnect"
    assert state.session_id == "" and state.seq is None and state.invalid_session_count == 1
    assert close_error_kind(4014)[0] == "E_PERM" and close_error_kind(4014)[1] == EXIT_PERM
    assert close_error_kind(4004)[0] == "E_AUTH"
    assert http_error_kind(401)[0] == "E_AUTH" and http_error_kind(403)[0] == "E_PERM"
    assert http_error_kind(429)[1] == EXIT_NET and retry_after_seconds('{"retry_after":999}', "5") == 300.0

    # 5) 轮询 + Webhook 分支：游标推进、仅通过过滤的任务经 ?wait=true 出站且令牌脱敏。
    cfg.last_message_id, state.last_message_id = "0", "0"
    rest2 = MemoryRest(cfg)
    state2 = SessionState(last_message_id="0", self_user_id="100000000000000099")
    await poll_channel_messages(cfg, state2, rest2)
    assert state2.tasks_seen == 1 and rest2.webhook_calls == 1 and int(cfg.last_message_id) > 0
    assert all(cfg.webhook_token not in u and cfg.bot_token not in u for _, u, _ in rest2.requests)
    assert any(u.endswith("/***") and "/api/webhooks/" in u for _, u, _ in rest2.requests)
    webhook_url = (f"{cfg.discord_api_base}/api/webhooks/{cfg.webhook_id}/"
                   f"{cfg.webhook_token}?wait=true")
    assert cfg.webhook_token not in sanitize_url(webhook_url)
    assert cfg.bot_token not in safe_msg("Authorization: Bot " + cfg.bot_token, cfg)
    print("self-check ok")
    emit_log("INFO", "selftest.ok", 0, "offline state machine and redaction checks passed", cfg, state=state)
```
条件：仅离线内存执行，不读取环境变量以外的凭据、不联网、不写文件；断言覆盖清单全部调用链与主要失败分支。
检测/噪声：无系统或网络可观测行为；仅向 `stdout` 打印 `self-check ok` 并向 `stderr` 写 `selftest.ok` 一行日志。

### 11. 命令行入口、异常收束与退出码

本段定义 `LabParser`（把参数错误从 argparse 默认退出码 2 改为 D02 的 `E_ARG`/退出 1）、`build_parser` 与 `main`：默认 `--selftest` 在内存中生成测试占位令牌，`--run` 要求真实注入的测试令牌并启动本地 mock；所有 `CardError` 与未预期异常统一在 `main` 记 `fatal` 并返回 0–4 退出码。

```python
# discord_gateway_lab.py 第 11/11 段：命令行入口、异常收束与退出码
class LabParser(argparse.ArgumentParser):
    """把 argparse 参数错误统一改为 D02 的 E_ARG(1)，避免默认的退出码 2 与网络错误混淆。"""

    def error(self, message: str) -> None:
        raise CardError(EXIT_ARG, "E_ARG", f"argument error: {message}")


# build_parser：声明本卡选项；两个令牌不设命令行参数，避免出现在进程列表中。
def build_parser() -> LabParser:
    p = LabParser(prog="discord_gateway_lab.py", description="Discord gateway/webhook lab (R-C2X-114)")
    p.add_argument("--config", help="JSON config path (CSKF_CONFIG > ./cskf.json)")
    p.add_argument("--log-level", help="DEBUG|INFO|WARN|ERROR")
    p.add_argument("--mode", default="both", choices=("bot_gateway", "webhook", "poll", "both"))
    p.add_argument("--rounds", type=int, default=1, help="1-100 rounds or expected dispatches")
    p.add_argument("--poll-interval", type=int, default=DEFAULT_POLL_INTERVAL, help="1-3600 seconds")
    p.add_argument("--local-port", type=int, default=8080, help="loopback mock HTTP port; WS uses port+1")
    p.add_argument("--timeout", type=int, default=10, help="1-120 seconds per HTTP/WS wait")
    p.add_argument("--inject", default="", choices=sorted(INJECT_CASES),
                   help="mock fault: 4014|4004|429|invalid_session|disconnect")
    p.add_argument("--selftest", action="store_true", help="run offline self-check (default)")
    p.add_argument("--run", action="store_true", help="start loopback mock and run live branches")
    return p


# main：解析参数、四层合并配置、分派 --selftest/--run，并分层捕获异常返回 D02 退出码。
def main(argv: list[str] | None = None) -> int:
    cfg = Config()
    state = SessionState()
    try:
        args = build_parser().parse_args(argv)
        cfg = build_config(args)
        # --selftest 用运行时随机生成的假测试令牌，不含任何真实凭据，也不在日志中明文出现。
        if cfg.selftest:
            cfg.bot_token = "cskf-lab-test-" + secrets.token_hex(12)
            cfg.webhook_token = "cskf-lab-test-" + secrets.token_hex(12)
        emit_log("INFO", "config.loaded", 0,
                 f"config loaded: base={cfg.discord_api_base} guild={cfg.guild_id} "
                 f"channel={cfg.channel_id} bot_token=*** webhook_token=*** "
                 f"mode={cfg.mode} inject={cfg.inject or 'none'}", cfg, state=state)
        state.last_message_id = cfg.last_message_id
        if cfg.selftest:
            emit_log("INFO", "selftest.begin", 0, "offline in-memory self-check started", cfg, state=state)
            asyncio.run(selftest_async(cfg, state))
        else:
            asyncio.run(run_lab(cfg, state))
        return EXIT_OK
    except CardError as exc:
        # 受控错误原样透传退出码与短码，detail 已经过 safe_msg 脱敏。
        emit_log("ERROR", "fatal", exc.code, "aborted", cfg, state=state,
                 err=f"{exc.short}: {safe_msg(exc.detail, cfg)}")
        return exc.code
    except Exception as exc:
        # 未预期异常统一归 E_INTERNAL(2)，不输出可能含敏感信息的异常对象原文。
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception", cfg, state=state,
                 err=f"E_INTERNAL: {type(exc).__name__}")
        return EXIT_NET


if __name__ == "__main__":
    raise SystemExit(main())
```
条件：见卡头前提；`--run` 的 `CSKF_BOT_TOKEN`、`CSKF_WEBHOOK_TOKEN` 须为自建测试应用生成的测试值，退出后轮换或吊销。
检测/噪声：`fatal` 日志按 D02 短码输出 `E_AUTH`/`E_PERM`/`E_RATE_LIMIT` 等，不含令牌与任务正文；`--selftest` 不产生网络或文件事件。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不生成令牌、不联网 | 0 | `E_OK` |
| `--selftest`（默认） | 仅标准库在内存中跑通 `/v10/gateway/bot`、Hello/Identify(op 2, intents=34281)、READY、MESSAGE_CREATE 过滤、`message_reference` 回复、心跳 ACK、Resume(op 6)、Invalid Session(op 9)、Webhook `?wait=true` 与 `after/limit` 轮询及脱敏断言；stdout 输出 `self-check ok` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--run --mode bot_gateway` | 本地 mock 上完成网关握手、心跳、任务过滤与回复；`--inject disconnect`/`invalid_session` 触发会话恢复或重新 Identify | 0 | `E_OK`（`gateway.ready`/`task.recv`/`reply.sent`/`lab.summary`） |
| `--run --mode poll` / `webhook` / `both` | 按 `after=<LAST_MESSAGE_ID>&limit=100` 拉任务并只经 Webhook 回传；`both` 顺序执行网关、轮询与一次 Webhook 回执 | 0 | `E_OK`（`poll.get`/`poll.cursor`/`webhook.sent`） |
| `404` 响应或资源不存在 | REST 返回非 200 时按状态分类，不重试写请求 | 1 | `E_NOT_FOUND`（`fatal`） |
| 参数错误、枚举越界、`<DISCORD_API_BASE>` 指向非回环/非 `.test`、实时模式缺令牌 | 建立连接前拒绝，不向外部地址发请求 | 1 | `E_ARG`（`fatal`） |
| HTTP 401 / 403；网关关闭码 4004 / 4014 / 4010–4013 | 401/4004 归鉴权失败，403/4014 归权限不足；4014 与 4004 立即停止且不重试 | 4 | `E_AUTH` / `E_PERM`（`gateway.close`/`fatal`） |
| HTTP 429 | 按 `retry_after` 退避（封顶 300 秒）后对写请求最多重试一次，仍失败按网络类退出 | 2 | `E_RATE_LIMIT`（`fatal`） |
| 网关 4007 / 4009 / 1006 或 `Invalid Session`(op 9) | 4007/4009 清空 `session_id`/`seq` 后重新 Identify；会话仍有效时发 `Resume`(op 6)；重连 3 次耗尽后退出 | 2 | `E_NET` / `E_TIMEOUT`（`gateway.close`/`gateway.invalid_session`/`fatal`） |
| 心跳漏 ACK、连接超时、5xx、缺少 `websockets`/`httpx` | 心跳等待超时或依赖缺失即中止；5xx 按 `E_INTERNAL` 退出 | 2 或 3 | `E_TIMEOUT` / `E_INTERNAL` / `E_VERIFY` |
| JSON 语法错误、BOM、重复键、`NaN/Infinity`、字段类型不符、单帧超 1 MiB | 配置或网关帧解析阶段拒绝，不发起后续请求 | 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` |
| 回环端口 `<LOCAL_PORT>` 或 `<LOCAL_PORT>+1` 绑定被拒、配置文件读取被拒 | 启动 mock 前或读取配置时失败 | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

以下观测点面向防守方，按清单要求与 D02/D03/D04 口径整理；本卡为 `文档核对`，未采集实机事件，规则名与阈值**写卡时回填**。

- **网关 WSS 长连接、约 41 秒心跳与重连**：TLS 443 上出现单条持续时间远长于普通 API 调用的 WebSocket 升级连接（HTTP `Upgrade: websocket`、101 切换），后续以约 `41250 ms` 间隔出现固定小帧 `{"op":1,"d":<seq|null>}` 与 `{"op":11}` ACK（流量被 TLS 加密时不可见明文，仅见周期性的小包尺寸与方向交替）。断线重连表现为同一 443 目标上反复 `ClientHello → 101 → 短时断开`；会话有效时重连后首帧为 `{"op":6,...}`（Resume），`Invalid Session` 或 `4007`/`4009` 后首帧变为 `{"op":2,...}`（Identify）且 `intents=34281`。误报来自合法 Discord 客户端与官方集成，需结合目的主机、进程身份与心跳周期共同判定而非仅凭长连接。
- **REST 发消息/拉消息与 Webhook 路径**：代理与出口流量日志可见 `GET /v10/gateway/bot`（`Authorization: Bot <BOT_TOKEN>`）、`POST /api/v10/channels/<CHANNEL_ID>/messages`、`GET /api/v10/channels/<CHANNEL_ID>/messages?after=<LAST_MESSAGE_ID>&limit=100` 与 `POST /api/webhooks/<WEBHOOK_ID>/<WEBHOOK_TOKEN>?wait=true`。Webhook 路径含令牌段，日志留存前必须脱敏；`?wait=true` 与固定 `<CHANNEL_ID>` 的反复组合是更具体的线索。合法机器人集成也会请求同类路径，误报条件需按自建测试应用 ID、频道 ID 与时间窗排除。
- **HTTP 401/403/429 与关闭码 4014/4004**：401 表示 token 失效或错误，403 表示 scope/频道权限不足（缺少 View Channels、Read Message History 或 Send Messages），429 表示触发限流并带 `retry_after`；WebSocket 关闭帧中的 `4014` 专指特权 intent（本卡为 `MESSAGE_CONTENT`）未在测试应用开启，`4004` 指鉴权失败，`4007` 为无效 seq，`4009` 为会话超时。代理日志与客户端 `gateway.close`/`fatal` 事件可按时间对齐定位具体失败原因；4014 后再重复 Identify 属于配置错误而非网络抖动。
- **测试服务器审计日志**：在隔离测试服务器可核对 bot 被添加到测试服务器的时间与操作者、`bot` scope 授权记录、特权 intent 开关变更、webhook 在单独测试频道的创建记录，以及频道内任务/回执消息的创建与删除事件。审计日志中的消息删除若紧跟带 `<TASK_PREFIX>` 的消息，是读后删除式信箱通道的辅助线索；本卡代码**不删除消息**，只作审计面说明。对应字段与保留期依测试服务器配置，写卡时回填。
- **ATT&CK 回填**：`T1102.002`（Web Service: Bidirectional Communication，Webhook/Bot 以同一 SaaS 承载双向任务与结果；Webhook 出站单向、网关或轮询补收入站，合起来构成双向通道）与 `T1071.001`（Application Layer Protocol: Web Protocols，HTTPS/443 上的 REST 与 WSS 长连接）。编号与名称仅作出处标注，库内该卡专属检测规则映射条目与具体规则名**写卡时回填**；相近信箱式通道的检测讨论见 [Slack接触点](../caldera/Slack接触点.md) 与 [云SaaS轮询](../channel/云SaaS轮询.md)，审计与停止条件见 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。

## 清理与回滚

- **停止程序与本地监听**：`--run` 结束或 `Ctrl+C` 后由 `run_lab` 的 `finally` 关闭 `httpx.AsyncClient` 与 `LabMock`（HTTP/WS 服务）；复验本地回环端口 `<LOCAL_PORT>` 与 `<LOCAL_PORT>+1` 不再监听，进程列表中无残留 `discord_gateway_lab.py`。
- **测试服务端回滚**：在隔离测试应用中吊销测试 bot token 与 webhook（删除 webhook 即令 `<WEBHOOK_ID>`/`<WEBHOOK_TOKEN>` 失效），把 bot 从测试服务器移出，关闭 `MESSAGE_CONTENT` 特权 intent，删除仅用于本实验的测试频道及其中消息；复验测试应用后台无残留 bot、webhook 与特权权限，测试服务器审计日志留存按靶场规定处理。
- **凭据与环境变量**：清除当前 shell 中临时设置的 `CSKF_BOT_TOKEN`、`CSKF_WEBHOOK_TOKEN`、`CSKF_DISCORD_API_BASE`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL` 等（Bash `unset CSKF_*`；PowerShell `Remove-Item Env:CSKF_*`），删除未入库的临时 `cskf.json` 与重定向的 `stderr` JSONL 日志；检查仓库中不含令牌、日志与编译产物。
- **临时文件与快照**：删除 `python3 -m py_compile` 生成的 `__pycache__`；若靶场为采集临时启用代理日志、TLS 解密或测试证书，按备份配置恢复并删除采集副本；优先恢复实验虚拟机快照以回到测试前状态。
- **复验方法**：`python3 discord_gateway_lab.py --selftest` 应输出 `self-check ok` 且退出 0；确认 mock 未启动、未绑定端口、未产生 `cskf.jsonl`；用测试应用后台核对无有效 bot token 与 webhook。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-114 需求行与认领约定；本次按限制只写卡文件，未改 README 与交接表）。
- [协议与帧格式约定](../协议与帧格式约定.md)（D03，本卡不套用其 4 字节长度前缀）、[server/API契约](../server/API契约.md)（D04，本卡不调用其 `/register`、`/poll`、`/result`）、[Slack接触点](../caldera/Slack接触点.md) 与 [云SaaS轮询](../channel/云SaaS轮询.md)（信箱式通道与本地 mock 的对照）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（隔离与停止条件）。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 版本/范围 | 核对内容 |
| --- | --- | --- | --- |
| Discord Developer Documentation：Gateway、Intents、Webhooks、REST API | Discord（外部 SaaS 官方文档，本卡不记录其服务地址） | 以官方在线文档为准；本卡按交接清单 R-C2X-114 行所列路径与 opcode 编写 | `GET /v10/gateway/bot`、`Authorization: Bot`、op 10/2/1/11/0/6/9 与 `heartbeat_interval`、`intents` 位掩码及特权 intent、4014/4004 关闭码、webhook `?wait=true` 与 `GET .../messages?after=...&limit=100` |
| Python 3.11+ 标准库文档：`asyncio`、`json`、`urllib.parse`、`argparse` | Python Software Foundation | Python 3.11+（D02 第 8 节基线） | 异步循环、`json.loads` 的 `object_pairs_hook`/`parse_constant`、URL 解析与参数错误收束 |
| websockets 文档与 httpx 文档 | 各自开源社区 | `websockets>=12.0,<16`、`httpx>=0.27`（仅在 `--run` 使用） | WebSocket 帧收发、关闭码 `ConnectionClosed.rcvd.code` 与异步 HTTP 客户端接口 |
| RFC 8259、RFC 9110、RFC 6585 | IETF | STD 90 / STD 97 / 2012-04 第 4 节 | JSON 语法、HTTP 400/401/403/404/429/5xx 语义与 `Retry-After` |
| MITRE ATT&CK：T1102.002 Web Service: Bidirectional Communication；T1071.001 Application Layer Protocol: Web Protocols | The MITRE Corporation | 页面版本以官方站点为准 | 检测观测对应的 technique 编号与名称（仅作出处标注） |

### 许可

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的平台名称、API 路径、opcode、关闭码、HTTP 状态码、MITRE ATT&CK 编号与标准编号归各自发布方所有，仅作出处标注与事实核对；未复制任何上游源码，未包含真实域名、公网 IP、令牌、凭据、密钥或可执行载荷。示例中的雪花 ID、测试令牌形态、时间戳与日志事件均为虚构示意值。
取得日期：2026-12-23。



