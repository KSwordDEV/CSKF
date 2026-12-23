# Caldera contact_tcp 接触点（R-C2X-81）
语言/运行时：Python 3.10+（`asyncio`，卡内程序仅用标准库；上游 Caldera 服务端要求 Python 3.11+） ｜ 平台与架构：Linux/Windows 服务端（仅本机回环监听） ｜ 依赖与版本：Caldera 4.x 固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`（Apache-2.0）的 `contact_tcp` 插件；卡内程序为 Python 3.10+ 标准库 ｜ 前提与权限：仅已授权本地隔离靶场与自建测试 agent，监听 `127.0.0.1`；绑定 1024 以下端口需管理员/root；不启动真实 ability、不连接外部主机 ｜ 动作：对照 `contact_tcp.py` 复现 `Contact.start → start_server/operation_loop → TcpSessionHandler.accept/_handshake → handle_heartbeat → TCPSession → send/_attempt_connection → handle_sessions` 的明文 TCP 长连接、每 20 秒单字节探活、空格加换行指令与 JSON 回包，并给出握手异常、找不到 session id、读超时分支 ｜ 占位符：`<C2_HOST>`、`<TCP_CONTACT_PORT>`、`<AGENT_PAW>`、`<CMD_TEXT>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-81 的可运行单文件教学实现，源文件保存为 `caldera_tcp_contact.py`（UTF-8 无 BOM）。程序在本机 `127.0.0.1` 上按 [contact_tcp.py](../../Caldera/app/contacts/contact_tcp.py)（固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`）的同一调用链建立原始 TCP 接触点：监听后向每个已注册会话每 20 秒写入一个 ASCII 空格字节探活；在 `operation_loop` 中调用内存版 `contact_svc.handle_heartbeat` 取指令，用「单空格 + 换行结尾的明文命令」下发，以 4096 字节循环读回 JSON 响应，再把 `dict(paw, results=[dict(id, output, status, agent_reported_time)])` 交回 `handle_heartbeat`。配套的本地回环测试 agent 只回显 `<CMD_TEXT>` 与固定状态，不执行任何系统命令。用途是让防守方与学习者在隔离靶场复现该传输/通道行为，对照检测观测验证长连接、探活节奏与明文 JSON 特征。

上游原文按原相对路径保存在库内 [Caldera/](../../Caldera/README.md)；本卡直接相关的文件为 [contact_tcp.py](../../Caldera/app/contacts/contact_tcp.py)（162 行）、[c_tcp_session.py](../../Caldera/app/contacts/utility/c_tcp_session.py)（32 行）、[contact_svc.py](../../Caldera/app/service/contact_svc.py)（212 行）、[default.yml](../../Caldera/conf/default.yml)（`app.contact.tcp: 0.0.0.0:7010`，第 19 行）、[c_agent.py](../../Caldera/app/objects/c_agent.py) 与 [h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py)。上游固定提交、许可与取得方式见 [来源说明：控制通道与远程任务](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)，逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)。[部署与contact对照](部署与contact对照.md) 第 106、145、345 行分别核对了 `operation_loop` 的 20 秒周期、配置改回环与 TCP 7010 的检测推断；[HTTP接触点服务](HTTP接触点服务.md) 给出同一提交的 `handle_heartbeat`/`encode_string`/`decode_bytes` 语义对照。

安全边界：卡内程序强制 `<C2_HOST>` 为回环地址 `127.0.0.1`，不与外部主机建连；`--cmd-text` 仅作为测试 agent 的回显文本，不交给 shell 执行；不打包、不下载、不执行 Caldera ability 或真实植入体，不写真实域名、公网 IP、令牌、凭据与密钥。配置注入、JSON Lines 日志、退出码与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。本卡证据状态为 `文档核对`：只静态阅读库内上游源码与官方文档，未安装 Caldera、未启动服务端或真实 agent、未采集实机事件；卡内程序提供 `--selftest` 只读自检，写卡时未运行，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`app.contact.tcp` 的读取与双任务启动**。`Contact.start` 调 `self.get_config('app.contact.tcp')` 得到 `host:port` 字符串，用 `self.start_server(*tcp.split(':'))` 创建监听任务，再创建 `self.operation_loop()` 任务（`contact_tcp.py` 第 25–29 行）。`split(':')` 只接受恰好一段冒号，IPv6 字面量会因解包参数个数不符而失败；`get_config` 位于库内未归档的 `app/utility/base_world.py`，本卡在命令行/环境变量/JSON 合并后拼出同一格式的 `app.contact.tcp` 字符串再按相同方式切分。上游默认 `0.0.0.0:7010`（`default.yml` 第 19 行）会监听所有网卡，隔离靶场必须改为 `127.0.0.1:<TCP_CONTACT_PORT>`（见 `部署与contact对照.md` 第 145 行）。
2. **`start_server` 与 `serve_forever`**。`start_server(host, port)` 用 `asyncio.start_server(self.tcp_handler.accept, host, port)` 建立服务，进入 `async with self.server: await self.server.serve_forever()`；仅捕获 `asyncio.CancelledError` 后调用 `server.close()` 与 `await server.wait_closed()` 并重新抛出（第 39–51 行）。绑定失败（`OSError`如 `EADDRINUSE`/`EACCES`）不在该方法内转换，会由 `register_contact` 的上层 `except Exception` 记 `Failed to start tcp contact: ...`（`contact_svc.py` 第 35–40 行）；本卡按 D02 把 `EACCES` 归退出码 4（`E_PERM`），其余绑定错误归退出码 2（`E_NET`）。
3. **`operation_loop` 与 `refresh` 的单字节探活**。循环体固定为 `await refresh() → await handle_sessions() → await asyncio.sleep(20)`（第 53–58 行），20 秒是**服务端侧固定周期**，不读取 agent 的 `sleep_min`/`sleep_max`，与 HTTP/DNS 接触点由 agent 决定心跳节奏不同。`refresh` 对每个会话执行 `session.write_bytes(str.encode(' '))`，只有 `socket.error` 才把会话从 `self.sessions` 移除（第 96–104 行）；`TCPSession.write_bytes` 只是 `_writer.write` 的薄包装（`c_tcp_session.py` 第 24–27 行），`StreamWriter.write` 为缓冲写，断链常不会在此同步抛 `socket.error`，失效会话往往要到下一次 `send` 读回时才暴露。探活字节无换行，与指令的「空格 + 换行结尾」不同。
4. **握手与 `accept` 的 profile 加工**。`accept(reader, writer)` 只把 `_handshake(reader)` 包在 `try/except` 中：`_handshake` 用 `await reader.readline()` 读一行并 `.strip()`，再 `json.loads`；失败仅记 `Handshake failed: ...` 并返回，不显式关闭 `writer`（第 106–112、144–147 行）。随后 `profile['executors'] = [e for e in profile['executors'].split(',') if e]` 把逗号串切成列表，`profile['contact'] = 'tcp'` 固定覆盖，调用 `contact_svc.handle_heartbeat(**profile)` 注册/更新 agent，再以 `TCPSession(id=self.generate_number(size=6), paw=agent.paw, reader=reader, writer=writer)` 建会话并追加到池，最后 `await self.send(new_session.id, agent.paw, timeout=5)` 把**agent 自己的 `paw` 作为第一条指令**发回（第 113–118 行）。这要求握手 JSON 必须含 `executors` 字符串；`contact_svc.handle_heartbeat` 位于 `try` 之外，其异常不由本方法兜底。上游 `generate_number(size=6)` 来自未归档的 `BaseWorld`，精确算法待核实，本卡用 6 位十进制随机串做等价教学替身。另需注意 `accept` 用 `agent, _` 丢弃了注册时 `handle_heartbeat` 返回的首批指令，若此时已有 link 被 `_convert_link_to_instruction` 标记 `collect`，该指令不会下发；本卡的内存版服务把一次性测试指令留到 `operation_loop` 首次取指令时返回，并在第 4 段注明该差异。
5. **`send` 的字节序列与错误元组**。`send(session_id, cmd, timeout=60)` 先按 `int(session_id)` 在会话池查找，找不到时记 ERROR 并返回 `(1, '~$ ', 'Could not find session with ID ...', '')`；找到后写 `b' '`、`time.sleep(0.01)`、写 `('%s\n' % cmd).encode()`，再 `_attempt_connection(session, timeout=timeout)`；若读到数据则 `json.loads` 并以 `.get` 取 `status`（缺省 1）、`pwd`（缺省 `'~$ '`）、`response`（缺省 `'No response provided'`）、`agent_reported_time`（缺省 `''`）；否则或任一异常均返回 `(1, '~$ ', 错误文本, '')`（第 120–142 行）。`time.sleep` 是阻塞调用，会暂停同一事件循环；`session_id` 先经 `int()` 转换，非数字会进入外层 `except Exception`。
6. **`_attempt_connection` 的 4096 字节循环与「读超时」真相**。该方法设 `buffer = 4096`、`data = b''`、`time.sleep(0.1)`，循环 `await session.read_bytes(4096)` 并累加，直到 `len(part) < buffer` 才 `break`；任何异常被记成 `"Timeout reached for session %s"` 并返回 `json.dumps(dict(status=1, pwd='~$ ', response=str(err)))`，最后以 UTF-8 解码返回（第 149–162 行）。注意 `send` 传入的 `timeout` 实参在 `_attempt_connection` 中**从未使用**：所谓读超时实际是读异常、EOF 或外部取消触发，而不是按 `timeout` 计时；响应恰好 4096 字节时还会继续等待下一次读。本卡按上游原样保留该语义，并在靶场编排外层另加 `asyncio.wait_for` 作为防挂死护栏（明确标注为教学扩展）。
7. **`handle_sessions` 的回包与二次编码注意**。按会话循环 `_, instructions = await contact_svc.handle_heartbeat(paw=session.paw)`，逐条指令 `self.log.debug('TCP instruction: %s' % instruction.id)`，调用 `send(session.id, self.decode_bytes(instruction.command), timeout=instruction.timeout)`，然后组装 `beacon = dict(paw=session.paw, results=[dict(id=instruction.id, output=self.encode_string(response), status=status, agent_reported_time=agent_reported_time)])` 再调 `handle_heartbeat(**beacon)`，最后 `await asyncio.sleep(instruction.sleep)`（第 68–86 行）。`response` 来自 agent JSON 的 `response` 字段，又被 `encode_string` 再编一次 Base64；agent 侧是否先编码过 `response` 属未归档的 Sandcat TCP 实现，本卡不推断，测试 agent 直接回显明文以便观察。单条指令异常仅记 `[-] operation exception: ...` 并继续下一条，`CancelledError` 单独重抛。
8. **与 HTTP/DNS 接触点的协议差异**。TCP 接触点没有 HTTP 的 `POST /beacon`、Base64 整包请求与 `sleep`/`watchdog`/`instructions` 响应字段，也没有 DNS 的 QNAME/TXT 分片；它是服务端主动轮询的长连接，握手一行 JSON，之后是服务端写空白字符 + 明文指令、agent 回 JSON 行。结果回传走同一个 `handle_heartbeat`（`contact_svc.py` 第 57–93 行），`results` 非空时服务端返回空指令列表（第 75–76 行）。`_sanitize_paw` 只保留 `\w`、`.`、`-`（第 106–112 行），`paw` 被清洗后与 `TCPSession.paw` 不一致会导致会话和 agent 脱节。
9. **停止路径与残留风险**。`Contact.stop()` 取消 `server_task` 与 `op_loop_task` 并 `gather(..., return_exceptions=True)`（第 31–37 行）；`start_server` 关闭监听服务器，`operation_loop` 在 `CancelledError` 中逐个 `sess.writer.close()` 并 `await wait_closed()` 后重抛（第 59–66 行）。握手失败时的 `writer` 未由此路径关闭，且会话池不做超时清理，只有 `refresh` 捕获到 `socket.error` 才移除；真实部署应在隔离快照中整体回收。

## 配置、占位符与日志

占位符按 D02 第 2 节命名。本卡只列实际用到的 D02 固定占位符 `<C2_HOST>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>`；`<TCP_CONTACT_PORT>`、`<AGENT_PAW>`、`<CMD_TEXT>` 是交接行 R-C2X-81 指定的本卡占位符，沿用 D02 的「命令行 > `CSKF_*` 环境变量 > JSON 小写下划线字段 > 编译期默认宏」四层注入规则，但未登记进 D02 固定表。默认值仅用于本机回环靶场，不是可部署配置。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，`127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `--c2-host` | 拼入 `app.contact.tcp` 的主机部分；本卡只接受回环 `127.0.0.1` |
| `<TCP_CONTACT_PORT>` | uint16，`7010`（上游 `default.yml` 第 19 行） | `tcp_contact_port` | `CSKF_TCP_CONTACT_PORT` | `CSKF_TCP_CONTACT_PORT_DEFAULT` | `--tcp-contact-port` | 拼入 `app.contact.tcp` 的端口部分；1–65535，建议 ≥1024 |
| `<AGENT_PAW>` | string，`labpaw` | `agent_paw` | `CSKF_AGENT_PAW` | `CSKF_AGENT_PAW_DEFAULT` | `--agent-paw` | 测试 agent 握手与首次回显的 `paw`；仅 `[A-Za-z0-9_.-]`，≤64 字符 |
| `<CMD_TEXT>` | string，`echo lab-ok` | `cmd_text` | `CSKF_CMD_TEXT` | `CSKF_CMD_TEXT_DEFAULT` | `--cmd-text` | 单条测试指令的明文回显内容；非空、≤1024、不含换行 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | ≤1 MiB，UTF-8 无 BOM，顶层对象；显式指定却不存在退出 1 |
| `<LOG_FILE>` | path，默认 `./cskf.jsonl` | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | `--log-file` | D02 JSON Lines 追加写；`-` 表示写 stderr，`--selftest` 不落盘 |
| `<LOG_LEVEL>` | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于该级别不写 |

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，无注释与尾随逗号）：

```json
{
  "c2_host": "127.0.0.1",
  "tcp_contact_port": 7010,
  "agent_paw": "labpaw",
  "cmd_text": "echo lab-ok",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；不含真实主机、令牌与凭据，测试后删除，不提交入库；四层合并顺序为命令行 > `CSKF_*` > JSON > 默认宏，显式 `--config` 不存在退出 1（`E_ARG`），JSON 语法/重复键/非对象/超 1 MiB 退出 3（`E_JSON`）。
检测/噪声：读取配置文件不产生目标侧改动；`config.loaded` 仅记合并后的主机、端口与日志级别，不打印配置全文或 `<CMD_TEXT>` 内容。

`stderr` 或 `<LOG_FILE>` 按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `caldera_tcp`）、`event`、`session_id`（会话 ID 或未注册时 `""`）、`task_id`（指令 ID 或无任务上下文 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.loaded`、`selftest.ok`、`server.started`、`handshake.ok`、`handshake.failed`、`probe.sent`、`instruction.sent`、`read.done`、`result.saved`、`session.closed`、`lab.ok`、`fatal`。一条虚构的成功流程日志示例（时间戳与会话 ID 为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"caldera_tcp","event":"server.started","session_id":"","task_id":"","rc":0,"msg":"tcp contact listening on 127.0.0.1:7010","remote_addr":"127.0.0.1:7010"}
{"ts":"2026-12-23T08:00:00.210Z","level":"INFO","component":"caldera_tcp","event":"handshake.ok","session_id":"","task_id":"","rc":0,"msg":"handshake profile accepted; session created","remote_addr":"127.0.0.1:7010","bytes":84}
{"ts":"2026-12-23T08:00:00.215Z","level":"INFO","component":"caldera_tcp","event":"instruction.sent","session_id":"123456","task_id":"lab-task-1","rc":0,"msg":"instruction sent with space+newline framing","remote_addr":"127.0.0.1:7010","bytes":24}
{"ts":"2026-12-23T08:00:00.330Z","level":"INFO","component":"caldera_tcp","event":"result.saved","session_id":"123456","task_id":"lab-task-1","rc":0,"msg":"beacon results handled by contact_svc","bytes":112}
```
条件：仅在已授权隔离靶场运行；日志由调用方保存到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 逐行校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 不写 `<CMD_TEXT>`、agent 回显正文或真实主机信息，必要时只记字节数。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；回环靶场完成握手、指令下发与结果回传并清理会话 |
| 1 | `E_ARG` | 未知参数或缺值；`<C2_HOST>` 非回环或格式非法；端口越界；`agent_paw` 含非法字符；`cmd_text` 含换行或超长；`log_level` 非枚举；显式 `--config` 不存在 |
| 2 | `E_NET` / `E_TIMEOUT` | 监听端口被占用或连接被拒（`E_NET`）；靶场编排超过外层护栏时间或读回未完成（`E_TIMEOUT`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | 配置文件语法错、BOM、非 UTF-8、重复键、顶层非对象或超 1 MiB（`E_JSON`）；字段类型不符（`E_VERIFY`）；握手 JSON 非法或 agent 回包缺少合法 JSON 结构（`E_FRAME`） |
| 4 | `E_PERM` | 绑定端口或打开 `<LOG_FILE>` 被拒（`PermissionError`） |

构建：`python3 -m py_compile caldera_tcp_contact.py`（Python 3.10+ 标准库，无需第三方包，不产生可提交二进制；仅检查语法）。

校验：`python3 caldera_tcp_contact.py --selftest --log-file -`（只读校验四层配置合并、`app.contact.tcp` 切分、Base64 与握手/回包字段拼装，不打开监听端口、不创建日志文件，期望末行 `selftest ok: ... no_network=1` 且退出码 0）。

## 代码单元

源码按职责分为 10 段；下方每段按源码顺序排列，依次是解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按序拼合（去掉每块首行的段标注注释）即得完整的 `caldera_tcp_contact.py`，由上方 `构建：`/`校验：` 命令直接处理。

### 1. 文件头、导入、协议常量与受控错误

本段声明 `caldera_tcp_contact.py` 的用途、依赖与安全边界，导入仅用标准库，并把上游 `contact_tcp.py` 的关键字节、缓冲与周期固定为常量。`CardError` 承载 D02 退出码与错误短码，供各层统一抛到 `main` 记 `fatal` 日志；`DEFAULTS` 只放隔离靶场默认值，不含真实地址、凭据或占位符字面量。

```python
# caldera_tcp_contact.py 第 1/10 段：文件头、导入、协议常量与受控错误
# 用途：本机回环复现 Caldera 4.x contact_tcp 的握手、20 秒单空格探活、
#       「空格 + 换行结尾」指令下发与 4096 字节循环读 JSON 回包。
# 输入：--config / CSKF_CONFIG（D02 四层配置）、--c2-host、--tcp-contact-port、
#       --agent-paw、--cmd-text、--log-file、--log-level、--selftest。
# 依赖：Python 3.10+ 标准库；对照 Caldera 固定提交 c6de8f6ae31e4913e7fe7903cf04e6923bb0296b。
# 输出：<LOG_FILE> 或 stderr 上的 D02 JSON Lines；stdout 上的 --selftest/--help 摘要；
#       退出码 0-4 按 D02 第 5.1 节。不执行系统命令，不连接外部主机。
import argparse
import asyncio
import base64
import json
import os
import random
import re
import socket
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# 协议常量：与 contact_tcp.py 固定提交的字段和字节序列逐项对齐。
# PROBE_BYTE 是 refresh 与 send 前置写出的单字节 ASCII 空格，不带换行。
PROBE_BYTE = b' '
# READ_BUFFER 是 _attempt_connection 每次 read 的上限字节数（L150）。
READ_BUFFER = 4096
# OP_LOOP_INTERVAL 是 operation_loop 每轮末尾的固定睡眠秒数（L58）。
OP_LOOP_INTERVAL = 20
# INITIAL_READ_DELAY 与 SEND_GAP_DELAY 复现上游两处 time.sleep（L152、L130）。
INITIAL_READ_DELAY = 0.1
SEND_GAP_DELAY = 0.01
# HANDSHAKE_TIMEOUT 是 accept 首次 send(agent.paw) 的超时实参（L118）。
HANDSHAKE_TIMEOUT = 5
# DEFAULT_TIMEOUT 是 send 的默认超时实参（L120）；上游 _attempt_connection 未实际使用它。
DEFAULT_TIMEOUT = 60
# LAB_OUTER_TIMEOUT 仅用于靶场编排防挂死，不是上游接触点参数。
LAB_OUTER_TIMEOUT = 30
# MAX_CFG_BYTES 为 D02 第 2.4 节配置文件上限 1 MiB。
MAX_CFG_BYTES = 1048576
# LOG_LEVELS 把 D02 日志级别映射到数值，数值越小越详细。
LOG_LEVELS = {'DEBUG': 0, 'INFO': 1, 'WARN': 2, 'ERROR': 3}
# PAW_PATTERN 与 contact_svc._sanitize_paw 允许的字符集合一致（\w、.、-）。
PAW_PATTERN = re.compile(r'^[A-Za-z0-9_.\-]{1,64}$')
# HOST_PATTERN 按 D02 第 2.2 节校验 host 字面量，不含 scheme、端口和路径。
HOST_PATTERN = re.compile(r'^[A-Za-z0-9.-]{1,253}$')
# DEFAULTS 对应四层注入的最低优先级：仅本机回环与虚构测试值。
DEFAULTS: Dict[str, Any] = {
    'c2_host': '127.0.0.1',
    'tcp_contact_port': 7010,
    'agent_paw': 'labpaw',
    'cmd_text': 'echo lab-ok',
    'log_file': './cskf.jsonl',
    'log_level': 'INFO',
}

class CardError(Exception):
    """受控错误：code 取 D02 第 5.1 节退出码 0-4，short 取第 5.2 节短码。

    输入 code/short/detail；作为异常抛出，由 main 统一记 fatal 日志并返回 code。
    非受控异常不继承本类，由 main 兜底为 E_INTERNAL(2)。
    """

    def __init__(self, code: int, short: str, detail: str):
        # 保存退出码、错误短码与单行中文/英文原因，供日志 err 字段使用。
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail
```
条件：见卡头前提；Python 3.10+ 标准库环境，源文件以 UTF-8 无 BOM 保存；本段仅声明常量与异常类型，不建立网络连接。
检测/噪声：无独立可观测行为，随主流程（配置合并、监听与握手）触发；仅导入标准库模块，不产生文件、进程或网络连接事件。

### 2. 四层配置合并与占位符校验

本段实现 D02 的合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > `DEFAULTS`。`load_config_file` 拒绝 BOM、非 UTF-8、重复键、非顶层对象与超 1 MiB；`validate_config` 强制 `<C2_HOST>` 为 `127.0.0.1`，校验端口、`paw`、`<CMD_TEXT>` 与日志级别，并把 `app.contact.tcp` 拼成与上游同格式的 `host:port` 字符串。

```python
# caldera_tcp_contact.py 第 2/10 段：四层配置合并与占位符校验

def _no_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    """object_pairs_hook：拒绝 JSON 重复键，避免同名字段被静默覆盖。

    输入为 json.loads 提供的键值对列表；输出为去重后的字典。
    发现重复键抛 CardError(3, 'E_JSON', ...)，由 main 记 fatal 日志。
    """
    result: Dict[str, Any] = {}
    for key, value in pairs:
        # 重复键按 D02 第 5.2 节归 E_JSON，不取“后者覆盖前者”的 Python 默认行为。
        if key in result:
            raise CardError(3, 'E_JSON', 'duplicate config key')
        result[key] = value
    return result


def load_config_file(path: str, explicit: bool) -> Dict[str, Any]:
    """读取 JSON 配置层；返回字段字典或空字典（默认文件不存在时）。

    输入 path 为配置文件路径，explicit 表示是否由 --config/CSKF_CONFIG 显式指定。
    显式指定但不存在退出 1（E_ARG），权限不足退出 4（E_PERM）；
    BOM/非 UTF-8/语法错/顶层非对象/超 1 MiB 退出 3（E_JSON）。
    """
    if not os.path.exists(path):
        # 默认 ./cskf.json 不存在时跳过文件层；显式指定则按 D02 第 3.2 节报 E_ARG。
        if explicit:
            raise CardError(1, 'E_ARG', 'explicit config file not found')
        return {}
    try:
        # 先限制体积再读取，防止超大文件进入内存；上限与 D02 一致。
        if os.path.getsize(path) > MAX_CFG_BYTES:
            raise CardError(3, 'E_JSON', 'config file exceeds 1 MiB')
        with open(path, 'rb') as handle:
            raw = handle.read()
    except PermissionError:
        # 文件权限不足归 E_PERM(4)，不继续合并其余层。
        raise CardError(4, 'E_PERM', 'config file read denied')
    except OSError as exc:
        # 其他文件系统错误归 E_NET(2)，保留 errno 文本便于排查。
        raise CardError(2, 'E_NET', 'config file read failed: %s' % exc.strerror)
    # UTF-8 无 BOM 是 D02 配置要求；BOM 直接按 E_JSON 拒绝。
    if raw.startswith(b'\xef\xbb\xbf'):
        raise CardError(3, 'E_JSON', 'UTF-8 BOM is not allowed')
    try:
        text = raw.decode('utf-8')
        data = json.loads(text, object_pairs_hook=_no_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError):
        # 非 UTF-8 或语法错误统一归 E_JSON(3)，不回显配置内容。
        raise CardError(3, 'E_JSON', 'config is not valid UTF-8 JSON')
    if not isinstance(data, dict):
        # D02 要求顶层必须是对象；数组/字符串/数字一律拒绝。
        raise CardError(3, 'E_JSON', 'config top level must be an object')
    return data


def merge_config(argv: List[str]) -> Tuple[Dict[str, Any], List[str]]:
    """按命令行 > 环境变量 > JSON > 默认宏合并配置，并返回被忽略的未知字段。

    输入 argv 为 sys.argv；输出 (最终配置字典, 未知字段名列表)。
    合并后由 validate_config 做类型与范围校验；本函数不打开网络端口。
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    # argparse 的 --help 会在 parse_args 内直接退出 0，不进入后续配置层。
    explicit = bool(args.config or os.environ.get('CSKF_CONFIG'))
    cfg_path = args.config or os.environ.get('CSKF_CONFIG') or './cskf.json'
    file_data = load_config_file(cfg_path, explicit)
    merged = dict(DEFAULTS)
    # 先铺 JSON 文件层；未知字段留到 WARN 日志，不打印字段值。
    merged.update({k: v for k, v in file_data.items() if k in DEFAULTS})
    unknown = sorted(k for k in file_data if k not in DEFAULTS)
    # 环境变量层：只对存在且非空的 CSKF_* 覆盖，避免空串抹掉默认值。
    env_map = {
        'c2_host': 'CSKF_C2_HOST',
        'tcp_contact_port': 'CSKF_TCP_CONTACT_PORT',
        'agent_paw': 'CSKF_AGENT_PAW',
        'cmd_text': 'CSKF_CMD_TEXT',
        'log_file': 'CSKF_LOG_FILE',
        'log_level': 'CSKF_LOG_LEVEL',
    }
    for key, env_name in env_map.items():
        env_value = os.environ.get(env_name)
        if env_value:
            merged[key] = env_value
    # 命令行层优先级最高；仅覆盖显式传入的非 None 参数。
    for key in DEFAULTS:
        if getattr(args, key, None) is not None:
            merged[key] = getattr(args, key)
    # 运行模式标记只来自命令行，不进入 JSON 文件层，供 --selftest 跳过日志文件。
    merged['selftest_mode'] = bool(args.selftest)
    return merged, unknown


def validate_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """校验合并后的最终配置，并组装 app.contact.tcp 字符串。

    输入为 merge_config 的输出字典；输出为补齐 app.contact.tcp 的同一字典。
    参数错误退出 1（E_ARG），字段类型不符退出 3（E_VERIFY）；
    不修改文件系统，不绑定端口。
    """
    host = cfg['c2_host']
    if not isinstance(host, str) or not HOST_PATTERN.match(host):
        # 主机格式按 D02 第 2.2 节：1-253 字符，不含 scheme、端口和路径。
        raise CardError(1, 'E_ARG', 'invalid c2_host format')
    if host != '127.0.0.1':
        # 本卡安全边界：只允许本机回环，禁止指向任何外部主机。
        raise CardError(1, 'E_ARG', 'loopback 127.0.0.1 required for this lab card')
    raw_port = cfg['tcp_contact_port']
    # 环境变量层是字符串，JSON 层可能是整数；统一按十进制解析后再判类型。
    if isinstance(raw_port, bool) or not isinstance(raw_port, (int, str)):
        raise CardError(3, 'E_VERIFY', 'tcp_contact_port has wrong type')
    try:
        port = int(raw_port)
    except ValueError:
        # D02 第 3.2 节：数字解析失败归 E_VERIFY(3)。
        raise CardError(3, 'E_VERIFY', 'tcp_contact_port is not decimal')
    if not 1 <= port <= 65535:
        # 0 与 65536 及以上均非法，返回 E_ARG(1)。
        raise CardError(1, 'E_ARG', 'tcp_contact_port out of range')
    cfg['tcp_contact_port'] = port
    paw = cfg['agent_paw']
    if not isinstance(paw, str) or not PAW_PATTERN.match(paw):
        # paw 字符集与 _sanitize_paw 一致，避免握手后被清洗导致会话脱节。
        raise CardError(1, 'E_ARG', 'invalid agent_paw characters')
    cmd = cfg['cmd_text']
    if (not isinstance(cmd, str) or not cmd.strip() or len(cmd) > 1024
            or '\n' in cmd or '\r' in cmd):
        # 指令以 \n 结尾，含换行的输入会破坏帧边界，必须在配置层拒绝。
        raise CardError(1, 'E_ARG', 'cmd_text empty, too long or contains newline')
    level = cfg['log_level']
    if not isinstance(level, str) or level not in LOG_LEVELS:
        # 日志级别非 D02 枚举归 E_ARG(1)。
        raise CardError(1, 'E_ARG', 'invalid log_level enum')
    if not isinstance(cfg['log_file'], str) or not cfg['log_file']:
        # 日志路径必须为非空字符串，'-' 表示写 stderr。
        raise CardError(1, 'E_ARG', 'invalid log_file')
    # 与 contact_tcp.py L27-28 一致：从配置取出 host:port 字符串，后续按 ':' 切分。
    cfg['app.contact.tcp'] = '%s:%d' % (host, port)
    return cfg
```
条件：见卡头前提；本段不联网、不写文件；`--config` 等入口参数由第 10 段 `build_parser` 提供，按段序拼合后可直接运行。
检测/噪声：无独立网络行为；`config.loaded` 只记主机、端口与日志级别，不输出 `<CMD_TEXT>`、`<AGENT_PAW>` 之外的敏感内容或配置全文。

### 3. D02 JSON Lines 日志与时间戳

本段实现固定字段日志器，逐行写 UTF-8 无 BOM 的 JSON 对象，按 `<LOG_LEVEL>` 过滤并截断过长 `msg`。 POSIX 下把日志权限设为仅当前用户可读写；`--selftest` 传 `log_file='-'` 只写 stderr，不落盘。

```python
# caldera_tcp_contact.py 第 3/10 段：D02 JSON Lines 日志与时间戳

def utc_now() -> str:
    """生成 D02 第 4.1 节要求的 RFC 3339 UTC 毫秒时间戳（带 Z）。

    无输入；输出形如 '2026-12-23T08:00:00.123Z' 的字符串。
    仅用于日志与agent回包的 agent_reported_time，不依赖本地时区。
    """
    stamp = datetime.now(timezone.utc)
    # 毫秒按 3 位补零，避免秒级或微秒级格式偏离 D02 约束。
    return stamp.strftime('%Y-%m-%dT%H:%M:%S.') + '%03dZ' % (stamp.microsecond // 1000)


class JsonlLogger:
    """D02 第 4 节 JSON Lines 日志器；每行一个完整 JSON 对象，追加写。

    输入 log_file 路径（'-' 表示 stderr）与 log_level 枚举名。
    输出固定字段 ts/level/component/event/session_id/task_id/rc/msg 与可选字段；
    权限不足抛 CardError(4, 'E_PERM')，不产生部分写入的错误提示。
    """

    def __init__(self, log_file: str, level_name: str):
        # component 固定为 caldera_tcp，保证同一张卡内日志字段一致。
        self.component = 'caldera_tcp'
        self.min_level = LOG_LEVELS[level_name]
        self.stream = None
        if log_file == '-':
            # selftest 与只读模式直接写 stderr，不创建日志文件。
            self.stream = sys.stderr
            return
        try:
            # 追加写、UTF-8 无 BOM；父目录由调用方在靶场临时目录中预先准备。
            self.stream = open(log_file, 'a', encoding='utf-8', newline='\n')
            # POSIX 下收紧权限到 0600，Windows 仍由调用方使用受控临时目录。
            os.chmod(log_file, 0o600)
        except PermissionError:
            raise CardError(4, 'E_PERM', 'log file open denied')
        except OSError as exc:
            raise CardError(2, 'E_NET', 'log file open failed: %s' % exc.strerror)

    def emit(self, level: str, event: str, rc: int = 0, msg: str = '',
             err: Optional[str] = None, session_id: str = '', task_id: str = '',
             remote_addr: Optional[str] = None, bytes_: Optional[int] = None,
             duration_ms: Optional[int] = None) -> None:
        """写一条日志；低于 min_level 的级别直接丢弃。

        输入均为 D02 第 4.1 节字段；rc 取 0-4，msg 截断到 256 字符并去掉换行。
        可选字段为 None 时省略，不写 null 占位；返回 None。
        """
        if LOG_LEVELS[level] < self.min_level:
            # 级别过滤在组装字典前执行，减少无谓序列化。
            return
        record: Dict[str, Any] = {
            'ts': utc_now(),
            'level': level,
            'component': self.component,
            'event': event,
            'session_id': session_id,
            'task_id': task_id,
            'rc': rc,
            'msg': msg.replace('\n', ' ').replace('\r', ' ')[:256],
        }
        # 可选字段仅在实际存在时附加，符合 D02 “不适用时省略”的要求。
        if err:
            record['err'] = err[:256]
        if remote_addr is not None:
            record['remote_addr'] = remote_addr
        if bytes_ is not None:
            record['bytes'] = bytes_
        if duration_ms is not None:
            record['duration_ms'] = duration_ms
        # 单行 JSON，不使用美化缩进，保证 JSONL 每行可由 jq -c . 解析。
        self.stream.write(json.dumps(record, ensure_ascii=False) + '\n')
        self.stream.flush()

    def close(self) -> None:
        """只关闭本对象自己打开的文件流；stderr 不关闭。

        无输入与返回值；在 main 的 finally 中调用，避免残留文件句柄。
        """
        if self.stream is not None and self.stream is not sys.stderr:
            self.stream.close()
            self.stream = None
```
条件：见卡头前提；`<LOG_FILE>` 指向仅当前用户可读写的临时目录，`--selftest` 用 `-` 不走文件层。
检测/噪声：日志为本程序自产记录，不是系统遥测；写文件在 Windows 可产生 Sysmon 11（FileCreate），在 Linux 可产生文件创建审计；`msg` 不含 `<CMD_TEXT>` 正文或密钥。

### 4. Base64 编解码、指令对象与内存版 contact_svc

本段用 `encode_string`/`decode_bytes` 对齐上游 `BaseWorld` 的 Base64 语义，并以 `LabContactService` 实现 [contact_svc.py](../../Caldera/app/service/contact_svc.py) 第 57–93、106–112、114–132、175–198 行中与本卡直接相关的心跳入口：`results` 弹出、`_sanitize_paw`、按 `paw` 查 agent、结果保存与一次性指令下发。所有状态留在内存，不写 Caldera 数据库或结果文件。

```python
# caldera_tcp_contact.py 第 4/10 段：Base64 编解码、指令对象与内存版 contact_svc

def encode_string(text: str) -> str:
    """模拟 BaseWorld.encode_string：UTF-8 文本转 Base64 文本。

    输入为任意单行或多行文本；输出为 ASCII Base64 字符串。
    对应 handle_sessions L80 的 output=self.encode_string(response)。
    """
    return base64.b64encode(text.encode('utf-8')).decode('ascii')


def decode_bytes(data: str) -> str:
    """模拟 BaseWorld.decode_bytes：Base64 解码为 UTF-8 文本并去首尾空白。

    输入为 Base64 文本（instruction.command）；输出为明文指令字符串。
    非法 Base64 或 UTF-8 抛 CardError(3, 'E_VERIFY')；对应 handle_sessions L76。
    """
    try:
        return base64.b64decode(data).decode('utf-8').strip()
    except (ValueError, UnicodeDecodeError):
        raise CardError(3, 'E_VERIFY', 'instruction command is not valid Base64 UTF-8')


class LabInstruction:
    """最小指令对象，字段对应 c_instruction.Instruction 在本卡中用到的部分。

    输入 command_text 为明文测试指令；id/sleep/timeout 为靶场固定示意值。
    command 字段按上游约定保存 Base64 文本，供 decode_bytes 还原后下发。
    """

    def __init__(self, command_text: str, instruction_id: str = 'lab-task-1'):
        # 上游把命令以 Base64 存入 instruction.command，下发前由 decode_bytes 解码。
        self.id = instruction_id
        self.command = encode_string(command_text)
        self.executor = 'sh'
        # sleep 对应 handle_sessions L82 的 asyncio.sleep(instruction.sleep)。
        self.sleep = 0
        # timeout 传给 send(L77)，但上游 _attempt_connection 并未实际使用它。
        self.timeout = DEFAULT_TIMEOUT


class LabContactService:
    """内存版 contact_svc：覆盖 handle_heartbeat 的注册、取指令与结果保存分支。

    输入 logger 与合并后的 cfg；输出为 (agent_dict, instructions_list)。
    不实现事件总线、文件落盘或 ability 执行；results 非空时按上游 L75-76 返回空指令。
    """

    def __init__(self, logger: JsonlLogger, cfg: Dict[str, Any]):
        # agents 以 paw 为键，模拟 data_svc.locate('agents', dict(paw=...))。
        self.logger = logger
        self.cfg = cfg
        self.agents: Dict[str, Dict[str, Any]] = {}
        self.report: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.results: List[Dict[str, Any]] = []
        self.instruction = LabInstruction(cfg['cmd_text'])
        self.issued = set()

    async def _sanitize_paw(self, input_paw: str) -> str:
        """复现 contact_svc.py L106-112：删除 \w、.、- 之外的全部字符。

        输入 paw 字符串；输出清洗后的字符串。清洗为空时下游仍按新 agent 处理。
        """
        return re.sub(r'[^\w.\-]', '', input_paw)

    async def _save(self, result: Dict[str, Any]) -> None:
        """复现 contact_svc.py L114-132 的字段落点（仅内存记录，不写文件）。

        输入 result 必须含 id/output/status/pid；缺失关键字段抛 CardError(3, 'E_FRAME')。
        返回 None；结果追加到 self.results 供靶场编排判定完成。
        """
        for key in ('id', 'output', 'status', 'pid'):
            # 上游 _save 直接访问 result.pid 与 result.id，这里显式检查并归类。
            if key not in result:
                raise CardError(3, 'E_FRAME', 'result missing %s' % key)
        # status 在上游 L121 转 int；0 成功、1 错误、124 超时（c_link.py 注释）。
        record = {
            'id': result['id'],
            'output': result['output'],
            'status': int(result['status']),
            'pid': int(result['pid']),
            'agent_reported_time': result.get('agent_reported_time', ''),
        }
        self.results.append(record)
        self.logger.emit('INFO', 'result.saved', rc=0, msg='beacon results handled by contact_svc',
                         task_id=str(record['id']), bytes_=len(record['output']))

    async def _get_instructions(self, agent: Dict[str, Any]) -> List[LabInstruction]:
        """按 agent 只下发一次测试指令，模拟 _get_instructions 的未领取筛选。

        输入 agent 字典；输出 0 或 1 条 LabInstruction。
        一次性下发避免靶场编排陷入无限指令循环；不涉及真实 operation/chain。
        """
        paw = agent['paw']
        if paw in self.issued:
            # 已领取过测试指令后返回空列表，等价于上游 link.collect 已置位。
            return []
        self.issued.add(paw)
        # @report 装饰器（contact_svc.py L16-24）把明文指令记入内存 report。
        self.report['TCP'].append({'paw': paw,
                                   'instructions': [decode_bytes(self.instruction.command)],
                                   'date': utc_now()})
        return [self.instruction]

    async def handle_heartbeat(self, **kwargs: Any) -> Tuple[Dict[str, Any], List[LabInstruction]]:
        """对应 contact_svc.py L57-93：统一入口处理注册、心跳、结果回传与取指令。

        输入 kwargs 即握手 profile 或回包 beacon；输出 (agent_dict, instructions)。
        已存在 paw 时刷新 last_seen；带 results 时只保存结果并返回空指令；
        新 paw 时创建 agent 并下发首批指令。
        """
        # L59：results 不是 agent 字段，先弹出；缺省空列表。
        results = kwargs.pop('results', [])
        old_paw = kwargs.get('paw')
        if old_paw:
            # L60-62：已有 paw 先按 _sanitize_paw 清洗，避免非法字符进入存储。
            kwargs['paw'] = await self._sanitize_paw(old_paw)
        paw = kwargs.get('paw') or self.cfg['agent_paw']
        if paw in self.agents:
            # L63-65：查到已有 agent，刷新动态字段并记心跳日志。
            agent = self.agents[paw]
            agent['last_seen'] = utc_now()
            self.logger.emit('DEBUG', 'heartbeat.incoming', msg='incoming tcp heartbeat',
                             session_id='', bytes_=0)
            for result in results:
                # L66-69：逐条保存回传结果；contact_tcp 的 beacon 未含 pid，教学桩补 0。
                # 完整 Caldera 中 Result(**result) 与 result['pid'] 的兼容关系见文末待核实说明。
                result.setdefault('pid', 0)
                await self._save(result)
            if results:
                # L75-76：本次是结果回传，不再附带新指令。
                return agent, []
            # L77：普通心跳按队列取指令，本卡为一次性测试指令。
            return agent, await self._get_instructions(agent)
        # L78-83：未找到 paw → 新建 agent；paw 缺失时取占位符注入的测试值。
        agent = {'paw': paw,
                 'contact': kwargs.get('contact', 'tcp'),
                 'executors': kwargs.get('executors', []),
                 'platform': kwargs.get('platform', ''),
                 'host': kwargs.get('host', ''),
                 'last_seen': utc_now()}
        self.agents[paw] = agent
        self.logger.emit('INFO', 'heartbeat.first', msg='first tcp heartbeat registered',
                         session_id='')
        # L84-93：bootstrap/deadman/event_svc 属完整 Caldera 行为，本卡不执行能力。
        # 与上游差异（教学简化）：上游新 agent 分支即返回首批指令（L93），但 accept 用
        # `agent, _ = ...`（L115）丢弃返回值，若此刻已有 link 被 collect 标记便会丢失；
        # 本卡把一次性测试指令留到 operation_loop 首次取指令时下发，以便观察完整回包链路。
        return agent, []
```
条件：见卡头前提；本段只操作内存结构，不访问 Caldera 数据服务、文件系统与外部服务；`results` 字段须含 `id`/`output`/`status`/`pid`。
检测/噪声：无独立网络行为；`result.saved` 与 `heartbeat.first` 只记事件与字节数，不输出回显正文或 `<CMD_TEXT>` 内容。

### 5. TCPSession、会话 ID 与握手接入

本段对应 [c_tcp_session.py](../../Caldera/app/contacts/utility/c_tcp_session.py) 第 4–32 行与 `contact_tcp.py` 第 89–118 行：`TCPSession` 保存 `id`/`paw` 与 `reader`/`writer`，`_handshake` 读一行 JSON，`refresh` 向每个会话写一个空格字节并剔除 `socket.error` 会话，`accept` 把 `executors` 逗号串切列表、置 `contact='tcp'`、注册心跳、建会话并回显 `paw`。`generate_number` 是未归档 `BaseWorld` 方法的教学替身，只生成 6 位十进制会话 ID。

```python
# caldera_tcp_contact.py 第 5/10 段：TCPSession、会话 ID 与握手接入

def generate_number(size: int = 6) -> str:
    """教学替身：生成 size 位十进制会话 ID，对应 BaseWorld.generate_number(size=6)。

    输入 size 为字符数（上游取 6）；输出为由数字组成的字符串。
    上游 BaseWorld 位于库内未归档文件，具体算法待核实；本函数仅保证位数与随机性。
    """
    # 只使用随机数字，不与真实主机或凭据关联；ID 仅在本进程会话池内有效。
    return ''.join(random.choice('0123456789') for _ in range(size))


class TCPSession:
    """对应 c_tcp_session.py L4-32：包装一对 asyncio 流与会话标识。

    输入 id/paw/reader/writer；unique 属性与 store 方法沿用上游按 paw 去重的语义。
    write_bytes/read_bytes 直接转调底层 StreamWriter/StreamReader。
    """

    def __init__(self, id: str, paw: str, reader: asyncio.StreamReader,
                 writer: asyncio.StreamWriter):
        # 会话 id 由 generate_number 生成，paw 来自 handle_heartbeat 返回的 agent.paw。
        self.id = id
        self.paw = paw
        self._reader = reader
        self._writer = writer

    @property
    def unique(self) -> str:
        """对应上游 unique 属性：由 paw 派生的去重键（此处保留可复现文本形式）。"""
        # 上游调用 BaseObject.hash('%s' % paw)，本卡无须数据库键，仅保留按 paw 去重语义。
        return 'paw:%s' % self.paw

    def write_bytes(self, data: bytes) -> None:
        """对应 c_tcp_session.py L24-27：缓冲写入，不等待对端确认。

        输入 bytes；返回 None。断链错误通常不会在此同步抛出，而在后续读或关闭时显现。
        """
        return self._writer.write(data)

    async def read_bytes(self, buffer: int) -> bytes:
        """对应 c_tcp_session.py L29-32：从 StreamReader 读至多 buffer 字节。

        输入 buffer 上限；输出已读字节串。流结束或异常时由调用方处理。
        """
        return await self._reader.read(buffer)

    async def close(self) -> None:
        """教学扩展：上游 TCPSession 无 close，由 operation_loop 直接操作 writer。

        无输入与返回值；在靶场结束或握手失败时关闭写端并等待完成，避免半开连接。
        """
        self._writer.close()
        try:
            await self._writer.wait_closed()
        except (ConnectionError, OSError):
            # 对端已重置时 wait_closed 可能抛连接错误，清理阶段按已关闭处理。
            pass


class TcpSessionHandler:
    """对应 contact_tcp.py L89-162：管理 TCP 会话池、握手、探活与指令收发。

    输入 services 与 logger；输出通过 self.sessions 维护活动会话。
    不含上游的认证与 TLS；仅用于 127.0.0.1 隔离靶场。
    """

    def __init__(self, services: Dict[str, Any], log: JsonlLogger):
        # services 字典至少包含 contact_svc；sessions 顺序即接入顺序。
        self.services = services
        self.log = log
        self.sessions: List[TCPSession] = []

    @staticmethod
    async def _handshake(reader: asyncio.StreamReader) -> Dict[str, Any]:
        """对应 contact_tcp.py L144-147：读一行 JSON 作为 agent profile。

        输入 StreamReader；输出解析后的字典。
        空行、非 UTF-8 或非法 JSON 抛异常，由 accept 记录握手失败。
        """
        # readline 一直读到 \n 或 EOF；strip 去掉首尾空白与换行符。
        profile_bites = (await reader.readline()).strip()
        # json.loads 要求顶层为对象；后续 accept 会直接索引 profile['executors']。
        return json.loads(profile_bites)

    async def refresh(self) -> None:
        """对应 contact_tcp.py L96-104：每轮向所有会话写单字节空格探活。

        无输入与返回值；只在捕获 socket.error 时把会话移出池。
        不校验对端是否真正读取，缓冲写成功不代表链路存活。
        """
        refreshed_sessions: List[TCPSession] = []
        for session in self.sessions:
            try:
                # 单字节 ASCII 空格（0x20），无换行；与指令帧的空格 + 换行区分。
                session.write_bytes(PROBE_BYTE)
                refreshed_sessions.append(session)
                self.log.emit('DEBUG', 'probe.sent', msg='single-space probe written',
                              session_id=str(session.id), remote_addr='127.0.0.1', bytes_=1)
            except socket.error:
                # 与上游一致：仅 socket.error 触发剔除，其余异常交由上层处理。
                self.log.emit('WARN', 'session.dropped', rc=2,
                              msg='refresh failed; session removed from pool',
                              session_id=str(session.id), err='E_NET: socket.error')
        # 原子替换会话池，避免遍历中删除元素导致漏检。
        self.sessions = refreshed_sessions

    async def accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """对应 contact_tcp.py L106-118：握手、注册 agent、建会话并回显 paw。

        输入为 asyncio.start_server 提供的读写流；返回 None。
        握手异常记 handshake.failed 并关闭本连接；注册异常同样记日志并关闭。
        """
        peer = writer.get_extra_info('peername')
        remote_addr = '%s:%s' % (peer[0], peer[1]) if peer else None
        self.log.emit('DEBUG', 'connection.accepted', msg='tcp connection accepted',
                      remote_addr=remote_addr)
        try:
            # L109：只把 _handshake 包在 try 中；非法 JSON/空行在此分支结束。
            profile = await self._handshake(reader)
        except Exception as exc:
            # L110-112：上游仅记调试日志并返回，未显式关闭 writer。
            self.log.emit('WARN', 'handshake.failed', rc=3,
                          msg='handshake failed: invalid profile line',
                          err='E_FRAME: %s' % type(exc).__name__, remote_addr=remote_addr,
                          bytes_=0)
            # 教学加固：主动关闭写端，避免握手失败连接滞留到进程退出。
            await TCPSession('', '', reader, writer).close()
            return
        try:
            # L113：executors 以逗号切分并丢弃空段，转成 agent.capabilities 可用列表。
            profile['executors'] = [e for e in profile['executors'].split(',') if e]
            # L114：强制标注接触点为 tcp，忽略握手 JSON 中自带的其他 contact 值。
            profile['contact'] = 'tcp'
            # L115：注册或更新 agent，并取首批指令；本卡在 accept 中不使用该返回值。
            agent, _ = await self.services.get('contact_svc').handle_heartbeat(**profile)
            # L116：新建会话；id 为 6 位会话号，paw 取服务端 agent.paw。
            new_session = TCPSession(id=generate_number(size=6), paw=agent['paw'],
                                     reader=reader, writer=writer)
            # L117：会话加入池后才可被 refresh 探活和 handle_sessions 调度。
            self.sessions.append(new_session)
            self.log.emit('INFO', 'handshake.ok', msg='handshake profile accepted; session created',
                          session_id=str(new_session.id), remote_addr=remote_addr, bytes_=1)
            # L118：首条下发指令就是 agent.paw 本身，超时实参为 5 秒。
            await self.send(new_session.id, agent['paw'], timeout=HANDSHAKE_TIMEOUT)
        except Exception as exc:
            # 教学加固：上游未捕获注册与首次 send 异常，这里记日志并回收连接。
            self.log.emit('ERROR', 'handshake.failed', rc=3,
                          msg='handshake registration failed',
                          err='E_FRAME: %s' % type(exc).__name__, remote_addr=remote_addr)
            await TCPSession('', '', reader, writer).close()
```
条件：见卡头前提；本段另需测试 agent 握手首行是单行 JSON 且含字符串字段 `executors`，否则走 `handshake.failed`；会话池只存在于当前进程内存。
检测/噪声：每条长连接在服务端表现为一次 `accept` 与后续单字节空格写出；`handshake.ok` 只记会话 ID 与远端地址，不记录 `executors` 明细或 `paw` 之外的主机信息。

### 6. 指令帧写出与 4096 字节循环读回

本段对应 `contact_tcp.py` 第 120–162 行：`send` 按 `int(session_id)` 找会话，写 `b' '`、阻塞 0.01 秒、写换行结尾的明文指令，再读回 JSON；找不到 session id、空响应与读异常均返回 `(1, '~$ ', 说明, '')`。`_attempt_connection` 保留上游 4096 字节循环与未使用 `timeout` 实参的事实，把读异常记成 `"Timeout reached for session ..."`。

```python
# caldera_tcp_contact.py 第 6/10 段：指令帧写出与 4096 字节循环读回

    async def send(self, session_id: int, cmd: str,
                   timeout: int = DEFAULT_TIMEOUT) -> Tuple[int, str, str, str]:
        """对应 contact_tcp.py L120-142：下发一条指令并等待 agent JSON 回包。

        输入 session_id（可被 int() 转换）、cmd 明文指令与 timeout 实参。
        输出四元组 (status, pwd, response, agent_reported_time)；
        找不到会话、空响应或任何异常时返回 status=1 与错误文本。
        """
        try:
            try:
                # L123：按 int(session_id) 在池中精确匹配；非数字会落入外层 except。
                session = next(i for i in self.sessions if i.id == int(session_id))
            except StopIteration:
                # L124-127：找不到会话 id 的显式失败分支，不向任何连接写数据。
                msg = 'Could not find session with ID %s' % session_id
                self.log.emit('ERROR', 'session.not_found', rc=1, msg=msg,
                               err='E_NOT_FOUND: session id absent', session_id=str(session_id))
                return 1, '~$ ', msg, ''
            # L129：先写单字节空格，作为下一条指令的起始分隔/提醒。
            session.write_bytes(PROBE_BYTE)
            # L130：上游用 time.sleep 阻塞事件循环 0.01 秒，本卡保留同一时序。
            time.sleep(SEND_GAP_DELAY)
            # L131：明文指令以 \n 结尾；不追加 Base64 或长度前缀。
            session.write_bytes(str.encode('%s\n' % cmd))
            self.log.emit('INFO', 'instruction.sent', msg='instruction sent with space+newline framing',
                          session_id=str(session.id), remote_addr='127.0.0.1', bytes_=len(cmd) + 1)
            # L132：timeout 实参按上游原样传入，但 _attempt_connection 未使用它。
            response = await self._attempt_connection(session, timeout=timeout)
            if response:
                # L134：agent 回包按 JSON 解析；字段缺失时用上游默认占位值。
                response = json.loads(response)
                return (response.get('status', 1),
                        response.get('pwd', '~$ '),
                        response.get('response', 'No response provided'),
                        response.get('agent_reported_time', ''))
            # L136-139：读到空串视为读取失败，返回 status=1。
            msg = 'Failed to read data from session %s' % session.id
            self.log.emit('ERROR', 'read.empty', rc=2, msg=msg,
                           err='E_NET: empty response', session_id=str(session.id))
            return 1, '~$ ', msg, ''
        except Exception as exc:
            # L140-142：JSON 解析失败、流异常等统一记 exception 并返回 status=1。
            self.log.emit('ERROR', 'send.failed', rc=2, msg='send failed',
                           err='E_FRAME: %s' % type(exc).__name__,
                           session_id=str(session_id))
            return 1, '~$ ', str(exc), ''

    async def _attempt_connection(self, session: TCPSession, timeout: int) -> str:
        """对应 contact_tcp.py L149-162：以 4096 字节循环读 agent 回包。

        输入 session 与 timeout（上游未使用）；输出 UTF-8 解码后的响应文本。
        读异常时记 "Timeout reached for session ..." 并返回 status=1 的 JSON 文本；
        正常读到短于 4096 字节的分片即结束循环。
        """
        # L150-152：固定 4096 字节缓冲，先阻塞 0.1 秒等待快速操作完成。
        buffer = READ_BUFFER
        data = b''
        time.sleep(INITIAL_READ_DELAY)
        started = time.monotonic()
        while True:
            try:
                # L155：reader.read(4096) 在收到任意字节或 EOF 时即返回。
                part = await session.read_bytes(buffer)
                data += part
                # L157-158：分片小于 4096 视为一条完整回包；恰好 4096 会继续等下一次读。
                if len(part) < buffer:
                    break
            except Exception as err:
                # L159-161：上游把一切读异常都报成超时，并包装为 JSON 字符串返回。
                self.log.emit('ERROR', 'read.timeout', rc=2,
                              msg='Timeout reached for session %s' % session.id,
                              err='E_TIMEOUT: %s' % type(err).__name__,
                              session_id=str(session.id))
                return json.dumps(dict(status=1, pwd='~$ ', response=str(err)))
        # L162：按 UTF-8 解码为文本，交给 send 做 json.loads。
        self.log.emit('DEBUG', 'read.done', msg='response bytes collected',
                      session_id=str(session.id), bytes_=len(data),
                      duration_ms=int((time.monotonic() - started) * 1000))
        return str(data, 'utf-8')
```
条件：见卡头前提；agent 回包须为可被 `json.loads` 解析的 UTF-8 文本且长度小于 4096 字节，读回才会终止；`timeout` 实参按上游语义不生效，靶场防挂死由外层 `asyncio.wait_for` 提供。
检测/噪声：每条指令在 TCP 流中表现为 `0x20` 单字节 + `<CMD_TEXT>\n` 明文写出，随后是一次 4096 字节上限的读回；`session.not_found`/`read.timeout` 记录对应失败分支，不写指令正文。

### 7. Contact 启动、监听与 operation_loop

本段对应 `contact_tcp.py` 第 12–66 行：`Contact.start` 读取 `app.contact.tcp` 并创建监听与操作循环两个任务；`start_server` 用 `asyncio.start_server` 进入 `serve_forever`；`operation_loop` 每轮 `refresh → handle_sessions → sleep(20)`；`stop` 取消两个任务并在 `CancelledError` 中关闭所有会话。取消与关闭路径是靶场回收监听端口的唯一正常入口。

```python
# caldera_tcp_contact.py 第 7/10 段：Contact 启动、监听与 operation_loop

class Contact:
    """对应 contact_tcp.py L12-86：TCP 接触点主对象与服务端轮询循环。

    输入 services 字典（含 contact_svc）与 cfg 合并配置；
    start/stop 分别创建与取消 server_task、op_loop_task，handle_sessions 见第 8 段。
    """

    def __init__(self, services: Dict[str, Any], cfg: Dict[str, Any]):
        # 名称固定 tcp，与 profile['contact'] = 'tcp' 和 contact_svc.report 的键对应。
        self.name = 'tcp'
        self.description = 'Accept beacons through a raw TCP socket'
        self.services = services
        self.cfg = cfg
        self.log = services['logger']
        self.contact_svc = services.get('contact_svc')
        # 会话处理器持有同一 service 字典，可在 accept 中调用 handle_heartbeat。
        self.tcp_handler = TcpSessionHandler(services, self.log)
        self.server_task: Optional[asyncio.Task] = None
        self.op_loop_task: Optional[asyncio.Task] = None
        self.server: Optional[asyncio.AbstractServer] = None

    def get_config(self, key: str) -> str:
        """对应 BaseWorld.get_config：本卡从合并后的配置字典取 app.contact.tcp。

        输入 key；输出 host:port 字符串。其他键不在本接触点使用。
        """
        return self.cfg[key]

    async def start(self) -> None:
        """对应 contact_tcp.py L25-29：取配置并并发启动监听与 20 秒轮询任务。

        无输入与返回值；主机/端口字符串按 ':' 切分后交给 start_server。
        """
        loop = asyncio.get_event_loop()
        # L27：读取 'app.contact.tcp'，格式在 validate_config 中固定为 host:port。
        tcp = self.get_config('app.contact.tcp')
        # L28：与上游一致用 split(':') 解包；IPv6 字面量不适用此切分方式。
        self.server_task = loop.create_task(self.start_server(*tcp.split(':')))
        # L29：操作循环独立成任务，与 accept 并发运行。
        self.op_loop_task = loop.create_task(self.operation_loop())

    async def stop(self) -> None:
        """对应 contact_tcp.py L31-37：取消两个任务并等待其清理完成。

        无输入与返回值；return_exceptions=True 使 CancelledError 不向外扩散。
        """
        tasks_to_stop = [t for t in (self.server_task, self.op_loop_task) if t is not None]
        for task in tasks_to_stop:
            # 只取消本对象创建的任务，不触碰事件循环中的其他任务。
            if task:
                task.cancel()
        if tasks_to_stop:
            _ = await asyncio.gather(*tasks_to_stop, return_exceptions=True)

    async def start_server(self, host: str, port: str) -> None:
        """对应 contact_tcp.py L39-51：绑定监听并持续接受连接。

        输入 host 与 port（上游为 split(':') 得到的字符串）；返回 None。
        仅 CancelledError 触发关闭；绑定失败向上抛给调用方按 D02 归类。
        """
        try:
            # 上游直接传入端口字符串；这里显式转 int，避免 getaddrinfo 的服务名歧义。
            self.server = await asyncio.start_server(self.tcp_handler.accept, host, int(port))
            self.log.emit('INFO', 'server.started', msg='tcp contact listening on %s:%s' % (host, port),
                          remote_addr='%s:%s' % (host, port))
            # serve_forever 持有监听直到被取消，不在连接结束时退出。
            async with self.server:
                await self.server.serve_forever()
        except asyncio.CancelledError:
            # L44-50：取消时关闭监听并 wait_closed，再重抛供 stop 的 gather 吸收。
            self.log.emit('DEBUG', 'server.canceled', msg='canceling TCP contact server task')
            if self.server:
                self.log.emit('DEBUG', 'server.closing', msg='closing TCP contact server')
                self.server.close()
                await self.server.wait_closed()
                self.log.emit('DEBUG', 'server.closed', msg='closed TCP contact server')
            raise

    async def operation_loop(self) -> None:
        """对应 contact_tcp.py L53-66：每 20 秒探活并处理各会话指令。

        无输入与返回值；取消时逐个关闭 writer 并等待关闭完成。
        """
        try:
            while True:
                # L56：先写单空格探活并剔除失效会话，避免向死连接下发指令。
                await self.tcp_handler.refresh()
                # L57：按当前会话池逐条取指令、下发并回传结果（第 8 段）。
                await self.handle_sessions()
                # L58：固定 20 秒等待，无抖动，不读取 agent 的 sleep_min/sleep_max。
                await asyncio.sleep(OP_LOOP_INTERVAL)
        except asyncio.CancelledError:
            # L59-65：取消路径逐个关闭会话写端，是会话池的集中回收点。
            self.log.emit('DEBUG', 'loop.canceled', msg='canceling TCP contact operation loop task')
            for sess in self.tcp_handler.sessions:
                self.log.emit('DEBUG', 'session.closing', msg='closing session',
                              session_id=str(sess.id))
                sess._writer.close()
                await sess._writer.wait_closed()
            self.log.emit('DEBUG', 'sessions.closed', msg='closed TCP contact sessions')
            raise
```
条件：见卡头前提；本段另需 `<TCP_CONTACT_PORT>` 未被占用且进程有权绑定 `127.0.0.1`；`operation_loop` 按上游为无限循环，需由 `stop()` 取消后才能退出。
检测/噪声：监听建立后主机可见 `127.0.0.1:<TCP_CONTACT_PORT>` 的 LISTEN 状态；每 20 秒向每个会话写出 1 字节 `0x20`；`server.canceled`/`sessions.closed` 标记清理完成。

### 8. handle_sessions 与回包组装

本段对应 `contact_tcp.py` 第 68–86 行：按会话取指令、解码 Base64 命令并调用 `send`，把返回的 `status`/`response`/`agent_reported_time` 组装成 `beacon=dict(paw, results=[dict(id, output, status, agent_reported_time)])` 再交回 `handle_heartbeat`，然后按 `instruction.sleep` 暂停。`CancelledError` 单独重抛，其余异常只记调试日志并继续，不移除会话。

```python
# caldera_tcp_contact.py 第 8/10 段：handle_sessions 与回包组装

    async def handle_sessions(self) -> None:
        """对应 contact_tcp.py L68-86：逐会话取指令、下发并回传结果。

        无输入与返回值；通过 contact_svc.handle_heartbeat 取指令与保存 results。
        单条指令异常仅记 operation.exception 并继续，CancelledError 重抛给停止路径。
        """
        for session in self.tcp_handler.sessions:
            # L70：只传 paw 调心跳，取回 (agent, instructions)；忽略 agent 返回对象。
            _, instructions = await self.contact_svc.handle_heartbeat(paw=session.paw)
            for instruction in instructions:
                try:
                    # L73：上游仅记 DEBUG 'TCP instruction: <id>'，这里用 D02 日志字段。
                    self.log.emit('DEBUG', 'instruction.dispatch',
                                  msg='tcp instruction selected',
                                  session_id=str(session.id), task_id=str(instruction.id))
                    # L74-78：decode_bytes 把 Base64 命令还原为明文，timeout 传给 send。
                    status, _, response, agent_reported_time = await self.tcp_handler.send(
                        session.id,
                        decode_bytes(instruction.command),
                        timeout=instruction.timeout
                    )
                    # L79-80：组装 beacon；output 再次经 encode_string 编为 Base64 文本。
                    # agent 侧 response 是否已编码取决于未归档的 Sandcat TCP 实现，本卡不推断。
                    beacon = dict(paw=session.paw,
                                  results=[dict(id=instruction.id,
                                                output=encode_string(response),
                                                status=status,
                                                agent_reported_time=agent_reported_time)])
                    # L81：把结果交回心跳服务；results 非空时服务端不再附带新指令。
                    await self.contact_svc.handle_heartbeat(**beacon)
                    # L82：按 instruction.sleep 暂停；本卡测试指令为 0 秒，无额外等待。
                    await asyncio.sleep(instruction.sleep)
                except asyncio.CancelledError:
                    # L83-84：取消必须重抛，否则 stop() 无法结束 operation_loop。
                    raise
                except Exception as exc:
                    # L85-86：上游记 '[-] operation exception: %s' 并继续下一条，不剔除会话。
                    self.log.emit('WARN', 'operation.exception', rc=2,
                                  msg='operation exception on instruction',
                                  err='E_FRAME: %s' % type(exc).__name__,
                                  session_id=str(session.id), task_id=str(instruction.id))
```
条件：见卡头前提；`instruction.command` 须为合法 Base64 UTF-8，`instruction.sleep` 为非负秒数；本卡一次性指令避免无限循环。
检测/噪声：服务端应用日志出现 `TCP instruction: <id>`（DEBUG）与 `Incoming tcp beacon from <paw>`（DEBUG）；网络侧为一次「空格 + 明文指令 + `\n`」写出和一次 JSON 回包读入；`output` 经 Base64 编码后进入结果记录，不在日志中展开。

### 9. 本机回环测试 agent

本段给出不执行系统命令的 `LabTcpAgent`：向 `127.0.0.1:<TCP_CONTACT_PORT>` 建立一条长连接，首行发送含 `executors` 逗号串与 `contact='tcp'` 的 JSON 握手 profile；随后忽略单字节探活、读取以 `\n` 结尾的指令，回显 `<CMD_TEXT>` 并组装 `status`/`pwd`/`response`/`agent_reported_time` JSON 行。它只用于观察传输帧与服务端处理，不代表真实 Caldera agent。

```python
# caldera_tcp_contact.py 第 9/10 段：本机回环测试 agent

class LabTcpAgent:
    """本机回环测试 agent：完成握手、接收探活与指令、回显 JSON 响应。

    输入合并后的 cfg 与 logger；输出通过 self.done 事件与 self.received 列表反映进度。
    不执行指令文本、不读取真实主机信息、不创建文件与持久化。
    """

    def __init__(self, cfg: Dict[str, Any], logger: JsonlLogger):
        # 握手字段仅含最小 profile，平台/主机使用虚构测试值，不含真实资产信息。
        self.cfg = cfg
        self.log = logger
        self.received: List[str] = []
        self.done = asyncio.Event()
        self._writer: Optional[asyncio.StreamWriter] = None

    async def _handle_command(self, cmd: str) -> None:
        """把一条明文指令包装成 contact_tcp 期望的 JSON 响应行。

        输入 cmd 为去掉首尾空格后的指令文本；返回 None。
        回显内容放在 response 字段；网络侧明文可见，日志只记字节数。
        """
        # 首次 send 下发的是 agent.paw，其余为 handle_sessions 下发的测试指令。
        payload = json.dumps(dict(status=0,
                                  pwd='~$ ',
                                  response=cmd,
                                  agent_reported_time=utc_now())).encode('utf-8') + b'\n'
        self.received.append(cmd)
        self.log.emit('DEBUG', 'agent.response', msg='test agent wrote JSON response',
                      bytes_=len(payload))
        # 必须与服务端保持同一条 TCP 连接，不能每轮重新建连。
        self._writer.write(payload)
        await self._writer.drain()
        # 收完首条指令即置完成事件，供靶场编排结束并回收连接。
        self.done.set()

    async def run(self) -> None:
        """连接本地接触点、发一行 JSON 握手并处理后续字节流。

        无输入与返回值；连接失败或握手超时向上抛 OSError/asyncio.TimeoutError。
        循环在 EOF 时退出并在 finally 中关闭写端。
        """
        host = self.cfg['c2_host']
        port = self.cfg['tcp_contact_port']
        reader, writer = await asyncio.open_connection(host, port)
        self._writer = writer
        try:
            # 握手 JSON 一行结尾加 \n；executors 为逗号串，contact 固定 tcp。
            profile = dict(paw=self.cfg['agent_paw'],
                           platform='lab',
                           executors='sh,cmd',
                           contact='tcp',
                           host='lab.test')
            writer.write(json.dumps(profile).encode('utf-8') + b'\n')
            await writer.drain()
            # accept 首次 send 会写 ' ' + '<paw>\n'，故 readline 结果带前导空格需 strip。
            first_line = await asyncio.wait_for(reader.readline(), timeout=HANDSHAKE_TIMEOUT)
            echoed_paw = first_line.decode('utf-8', errors='replace').strip()
            if echoed_paw != self.cfg['agent_paw']:
                self.log.emit('WARN', 'agent.paw_mismatch', rc=3,
                              msg='first response paw differs from handshake paw',
                              err='E_VERIFY: paw mismatch')
            buffer = b''
            while True:
                # 长连接持续读取；refresh 的单字节空格与指令行混在同一字节流中。
                chunk = await reader.read(READ_BUFFER)
                if not chunk:
                    # 服务端关闭连接或 cancel 路径关闭 writer，循环在此结束。
                    break
                buffer += chunk
                # 按 \n 切出完整指令行；前导探活空格由 strip 去掉，指令内部空格保留。
                while b'\n' in buffer:
                    line, buffer = buffer.split(b'\n', 1)
                    cmd = line.decode('utf-8', errors='replace').strip()
                    if cmd:
                        await self._handle_command(cmd)
        finally:
            # 无论正常 EOF 还是异常，均关闭测试 agent 写端并等待关闭。
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):
                pass
            self._writer = None
```
条件：见卡头前提；测试 agent 只连 `127.0.0.1` 且仅回显文本，不执行 `cmd`；首行 handshake 需含 `executors` 字符串。
检测/噪声：网络侧可见一条长连接、首行明文 JSON profile、服务端 1 字节空格探活与 `0x20 + <CMD_TEXT>\n` 指令、agent 回显 JSON 行；Sysmon 3（NetworkConnect）与防火墙连接日志记录该回环连接，Windows 上若启用回环过滤需按采集策略核对。

### 10. 离线自检、端到端编排与入口

本段把前 9 段组合成可执行的单文件程序：`run_selftest` 只做配置合并、`app.contact.tcp` 切分与编解码/字段拼装校验，不打开端口；`run_lab` 在本地回环启动接触点与测试 agent，用外层 `asyncio.wait_for` 兜底防挂死并调用 `Contact.stop()` 回收监听；`main` 统一把 `CardError` 与未预期异常映射为 D02 退出码 0–4 与 `fatal` 日志。

```python
# caldera_tcp_contact.py 第 10/10 段：离线自检、端到端编排与入口

def run_selftest(cfg: Dict[str, Any], logger: JsonlLogger) -> int:
    """只读自检：核对配置合并、host:port 切分与关键帧拼装，不联网。

    输入合并校验后的 cfg 与 logger；输出 0（E_OK）或抛 CardError。
    不创建监听、不打开文件、不发送任何字节，供 `校验：` 命令使用。
    """
    # 复现 contact_tcp.py L27-28 的读取与 split(':')，确认恰好两段。
    tcp = cfg['app.contact.tcp']
    host, port = tcp.split(':')
    if host != '127.0.0.1' or int(port) != cfg['tcp_contact_port']:
        # 防止配置合并与 app.contact.tcp 拼装出现不一致。
        raise CardError(3, 'E_VERIFY', 'app.contact.tcp mismatch')
    # 校验指令 Base64 往返与 beacon 回包字段结构与 handle_sessions L79-80 一致。
    command = LabInstruction(cfg['cmd_text'])
    if decode_bytes(command.command) != cfg['cmd_text']:
        raise CardError(3, 'E_VERIFY', 'instruction Base64 roundtrip mismatch')
    beacon = dict(paw=cfg['agent_paw'],
                  results=[dict(id=command.id, output=encode_string(cfg['cmd_text']),
                                status=0, agent_reported_time=utc_now())])
    if beacon['results'][0]['id'] != command.id or beacon['paw'] != cfg['agent_paw']:
        raise CardError(3, 'E_VERIFY', 'beacon structure mismatch')
    logger.emit('INFO', 'selftest.ok', msg='read-only selftest passed; no sockets opened', rc=0)
    # 打印可迁移摘要，不含真实主机、凭据或路径。
    print('selftest ok: host=%s port=%d paw=%s no_network=1'
          % (host, int(port), cfg['agent_paw']))
    return 0


async def _run_lab(cfg: Dict[str, Any], logger: JsonlLogger) -> int:
    """在回环上跑完一次握手、指令下发与结果保存，并回收监听与会话。

    输入 cfg 与 logger；输出 0（E_OK）。
    绑定失败或等待超时抛 OSError/asyncio.TimeoutError，由 run_lab 归类为退出码。
    """
    services: Dict[str, Any] = {'logger': logger}
    services['contact_svc'] = LabContactService(logger, cfg)
    contact = Contact(services, cfg)
    await contact.start()
    try:
        # 轮询等待 start_server 完成绑定，避免 agent 早于监听启动而连接被拒。
        for _ in range(50):
            if contact.server is not None and contact.server.sockets:
                break
            await asyncio.sleep(0.02)
        else:
            raise CardError(2, 'E_NET', 'tcp contact server did not bind in time')
        agent = LabTcpAgent(cfg, logger)
        agent_task = asyncio.create_task(agent.run())
        try:
            # 等待测试 agent 收完指令且 contact_svc 已记录结果，最多 10 秒。
            for _ in range(100):
                if agent.done.is_set() and services['contact_svc'].results:
                    break
                await asyncio.sleep(0.1)
            else:
                raise CardError(2, 'E_TIMEOUT', 'lab handshake or result did not complete')
            logger.emit('INFO', 'lab.ok', msg='loopback handshake, instruction and result completed',
                        rc=0, task_id='lab-task-1')
            return 0
        finally:
            # 先取消测试 agent，再停止接触点，避免残留 LISTEN 与半开会话。
            if not agent_task.done():
                agent_task.cancel()
                await asyncio.gather(agent_task, return_exceptions=True)
    finally:
        # stop() 取消 server_task 与 op_loop_task，并由 operation_loop 关闭各会话 writer。
        await contact.stop()


def run_lab(cfg: Dict[str, Any], logger: JsonlLogger) -> int:
    """端到端靶场编排入口：加外层超时护栏并把系统错误映射为 D02 退出码。

    输入 cfg 与 logger；输出 0–4，护栏 timeout 是教学扩展而非上游接触点参数。
    """
    try:
        # 外层 wait_for 仅防护 _attempt_connection 未使用 timeout 实参导致的潜在挂死。
        return asyncio.run(asyncio.wait_for(_run_lab(cfg, logger),
                                            timeout=LAB_OUTER_TIMEOUT))
    except asyncio.TimeoutError:
        # 超过外层护栏归 E_TIMEOUT(2)。
        raise CardError(2, 'E_TIMEOUT', 'lab exceeded outer timeout guard')
    except PermissionError:
        # 绑定端口或写日志权限不足归 E_PERM(4)。
        raise CardError(4, 'E_PERM', 'bind or log permission denied')
    except OSError as exc:
        # 端口占用、连接重置等系统网络错误归 E_NET(2)，不回显敏感地址。
        raise CardError(2, 'E_NET', 'socket error: %s' % exc.strerror)


def build_parser() -> argparse.ArgumentParser:
    """构造命令行入口；只定义本卡用到的占位符与运行模式参数。

    无输入；输出 ArgumentParser。未知参数由 argparse 退出 1（E_ARG）。
    """
    parser = argparse.ArgumentParser(description='Caldera contact_tcp lab reproduction (R-C2X-81)')
    parser.add_argument('--config', help='JSON config path (CSKF_CONFIG)')
    parser.add_argument('--c2-host', help='loopback host, must be 127.0.0.1 (CSKF_C2_HOST)')
    parser.add_argument('--tcp-contact-port', help='TCP contact port (CSKF_TCP_CONTACT_PORT)')
    parser.add_argument('--agent-paw', help='test agent paw (CSKF_AGENT_PAW)')
    parser.add_argument('--cmd-text', help='echo-only test text (CSKF_CMD_TEXT)')
    parser.add_argument('--log-file', help='JSONL log path or - for stderr (CSKF_LOG_FILE)')
    parser.add_argument('--log-level', choices=sorted(LOG_LEVELS), help='log level (CSKF_LOG_LEVEL)')
    parser.add_argument('--selftest', action='store_true', help='read-only check, no sockets')
    return parser


def main(argv: List[str]) -> int:
    """程序入口：四层配置合并、日志初始化、执行模式分发与统一错误归类。

    输入 argv 通常为 sys.argv；输出 D02 退出码 0–4。
    --help 由 argparse 直接退出 0；其余异常统一写 fatal 日志。
    """
    try:
        # merge_config 内部调用 build_parser，--help 在此直接退出 0。
        merged, unknown = merge_config(argv)
        cfg = validate_config(merged)
        # --selftest 强制把日志写 stderr，不创建 <LOG_FILE>。
        logger = JsonlLogger('-' if cfg.get('selftest_mode') else cfg['log_file'], cfg['log_level'])
        try:
            # 未知 JSON 字段按 D02 第 3 节记一次 WARN，不打印字段值。
            if unknown:
                logger.emit('WARN', 'config.unknown_fields', msg='unknown config fields ignored',
                            bytes_=len(unknown))
            logger.emit('INFO', 'config.loaded', msg='config loaded',
                        remote_addr=cfg['app.contact.tcp'])
            if cfg.get('selftest_mode'):
                return run_selftest(cfg, logger)
            return run_lab(cfg, logger)
        finally:
            # 无论成功或失败均关闭日志文件句柄，避免测试后残留锁定。
            logger.close()
    except CardError as exc:
        # 受控错误按自带 code/short 写 fatal 日志，不输出栈与配置全文。
        print('fatal [%s]: %s' % (exc.short, exc.detail), file=sys.stderr)
        return exc.code
    except Exception as exc:
        # 未预期异常按 D02 E_INTERNAL(2) 兜底，不泄漏异常细节到正式日志。
        print('fatal [E_INTERNAL]: %s' % type(exc).__name__, file=sys.stderr)
        return 2


# 仅在作为脚本直接运行时进入 main；被导入时不启动监听、不写日志。
if __name__ == '__main__':
    sys.exit(main(sys.argv))
```
条件：见卡头前提；`--selftest` 只读、不打开端口，`--help` 由 argparse 退出 0；端到端模式需 `<TCP_CONTACT_PORT>` 空闲且允许绑定回环地址。
检测/噪声：端到端模式产生完整长连接、探活与明文 JSON 帧，并在 `<LOG_FILE>` 写 `config.loaded`/`lab.ok`；`fatal` 行只含短码与简短原因，不含 `<CMD_TEXT>`、`<AGENT_PAW>` 之外的敏感数据。

## 预期行为与失败分支

| 情况 | 预期行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不创建监听与日志文件 | 0 | `E_OK` |
| `--selftest --log-file -` | 只验证四层合并、`app.contact.tcp` 切分、Base64 与 beacon 拼装，输出 `selftest ok: ... no_network=1`；不打开端口、不写文件 | 0 | `E_OK`（`selftest.ok`） |
| 回环端到端正常链路 | 测试 agent 发一行 JSON 握手 → `accept` 注册并回显 `paw` → `operation_loop` 首次 `refresh` 写单空格 → `handle_sessions` 发 `0x20 + <CMD_TEXT>\n` → agent 回 JSON → `beacon.results` 交回 `handle_heartbeat` → `Contact.stop()` 关闭监听与会话 | 0 | `E_OK`（`handshake.ok`/`instruction.sent`/`result.saved`/`lab.ok`） |
| 握手异常（空行、非 JSON、缺 `executors`） | `_handshake` 抛异常，`accept` 记 `handshake.failed` 并关闭该连接；不建 `TCPSession`，不进入会话池 | 服务端继续运行；本卡端到端编排报 2 | `E_FRAME`（`handshake.failed`） |
| 握手 JSON 非对象或 `executors` 非字符串 | `profile['executors'].split(',')` 抛 `AttributeError`，被 `accept` 的教学加固分支记录并关闭连接 | 服务端继续运行；本卡端到端编排报 2 | `E_FRAME`（`handshake.failed`） |
| 找不到 session id | `send` 中 `next(...)` 抛 `StopIteration`，记 ERROR 并返回 `(1, '~$ ', 'Could not find session with ID ...', '')`；不向任何连接写字节 | 0（接触点继续） | `E_NOT_FOUND`（`session.not_found`） |
| 读超时 / 读异常 / 过早 EOF | `_attempt_connection` 捕获异常，记 `Timeout reached for session <id>` 并返回 `status=1` 的 JSON 文本；`send` 再 `json.loads` 并把错误文本写入 `beacon.results[].output` | 0（接触点继续）；外层护栏超时为 2 | `E_TIMEOUT`（`read.timeout`） |
| agent 回包非合法 JSON | `send` 的 `json.loads` 抛异常，外层 `except Exception` 记 `send.failed` 并返回 `(1, '~$ ', str(exc), '')`；`handle_sessions` 的 `except` 记 `operation.exception` 并继续 | 0（接触点继续） | `E_FRAME`（`send.failed`/`operation.exception`） |
| agent 回包恰好 4096 字节或更长 | `_attempt_connection` 因 `len(part) < buffer` 不成立继续等待下一次读，直到后续数据或 EOF；上游 `timeout` 实参不切断该等待 | 可能挂到外层 30 秒护栏 | `E_TIMEOUT`（`read.timeout` 或 `lab` 超时） |
| `<C2_HOST>` 非 `127.0.0.1` 或格式非法 | 配置校验拒绝，不绑定任何端口 | 1 | `E_ARG`（`fatal`） |
| `<TCP_CONTACT_PORT>` 越界或 `<AGENT_PAW>`/`<CMD_TEXT>`/`<LOG_LEVEL>` 非法 | 配置校验拒绝，不创建监听与日志文件 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config` 不存在或不可读 | 文件层拒绝，不继续合并 | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 配置 BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB | 文件层拒绝 | 3 | `E_JSON` |
| 端口被占用或绑定被拒 | `start_server` 抛 `OSError`，`run_lab` 映射为网络/权限错误，并取消已创建任务 | 2 或 4 | `E_NET` / `E_PERM` |
| `paw` 含 `_sanitize_paw` 不保留的字符 | 服务端清洗后按新 `paw` 建 agent，与 `TCPSession.paw` 不一致；配置层已用 `PAW_PATTERN` 提前拒绝 | 1（配置层）或会话脱节 | `E_ARG`（`fatal`） |

上游 `contact_svc.handle_heartbeat` 接收 `beacon` 时要求 `results` 每项含 `id`、`output`、`status`、`pid`（`contact_svc.py` 第 66–74、114–132 行），而 `contact_tcp.py` 第 79–80 行组装的 `results` 只含 `id`/`output`/`status`/`agent_reported_time`；完整 Caldera 部署中 `Result(**result)` 与 `result['pid']` 的兼容关系取决于固定提交的实际运行路径，库内快照未给出该 TCP 专用的 `pid` 补齐代码，属**待核实项**。本卡的内存版 `_save` 显式校验 `pid`，并在 `handle_heartbeat` 处理 `results` 时为 `contact_tcp` 组装的 `beacon` 补 `pid=0`，保证回包链路可观察。

## 对应检测观测

以下观测点按库内 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 第 1–2 节、[部署与contact对照](部署与contact对照.md) 第 345 行（TCP 7010 行）、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 83–97 行与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；事件字段以目标系统版本 manifest 为准，规则名与阈值**写卡时回填**，未经实机验证。

- **长连接 TCP 会话**：`asyncio.start_server` 建立单端口监听后，每个 agent 保持一条长连接，不像 HTTP `/beacon` 每轮短连接。服务端 `ss -lntup` 可见 `127.0.0.1:<TCP_CONTACT_PORT>` LISTEN；连接期间可用 `ss -antp` 观察 ESTAB 且长时间不重建。防火墙连接日志、Zeek `conn.log`（`id.orig_h`/`id.resp_h`/`id.resp_p`/`duration`/`orig_bytes`/`resp_bytes`）与 Suricata `eve.json` 的 `flow` 字段可记录持续时间与字节数。库内字段读法见 [Zeek 连接方向与计数](../../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)；规则名与阈值**写卡时回填**。
- **每 20 秒单字节探活**：`operation_loop` 每轮 `refresh` 向所有会话写 `0x20`（ASCII 空格，1 字节，无换行），随后 `handle_sessions`，最后 `asyncio.sleep(20)`。包级抓包可见固定约 20 秒间隔的 1 字节 TCP PSH 段（探活可能与应用数据合并，不能把「每 20 秒恰好一个 1 字节包」当成硬阈值）；`send` 前置也会写同一字节。正常心跳、健康检查或私有协议也可能产生周期小包，需与同连接的后续明文 JSON 关联。对应规则名与阈值**写卡时回填**。
- **明文 JSON 指令与回包**：握手首行是单行 JSON（含 `executors` 逗号串与 `contact: "tcp"`）；指令是 `0x20` + `<CMD_TEXT>` + `\n`，无 Base64、无 TLS、无长度前缀；agent 回包为含 `status`/`pwd`/`response`/`agent_reported_time` 的 JSON 文本，以 4096 字节上限循环读取。只有做 TCP 流重组（Wireshark Follow TCP Stream、Zeek/Suricata 的协议解析或自定义流规则）才能看到完整帧，单包检测会漏掉跨包行；`cmd` 与 `response` 可含空格，不能用「纯小写字母行」匹配。对应规则名与阈值**写卡时回填**。
- **Sysmon 与主机侧**：agent 侧建立连接时可见 Sysmon 3（`NetworkConnect`，`DestinationPort` 为接触点端口、`Initiated=true`），服务端侧对应入站连接；若测试 agent 或 Caldera 服务由新建进程启动，可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`）与 Windows 安全日志 4688。`contact_tcp.py` 加载本身不产生 Sysmon 7（ImageLoad）特征模块或 Sysmon 8/10 跨进程操作；端口占用核对与进程关联见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)。指令执行后的子进程命令行取决于 agent 与 ability，本卡不执行系统命令，故不产生该侧事件。
- **应用日志与误报条件**：Caldera 应用日志（需 DEBUG）出现 `Accepting connection.`、`Handshake failed: ...`、`TCP instruction: <id>`、`[-] operation exception: ...` 与 `contact_svc` 的 `First time tcp beacon from <paw>`/`Incoming tcp beacon from <paw>`/`Received result for link <id> ...`（`contact_svc.py` 第 65、85、67–68 行）；`Malformed beacon` 属 HTTP 接触点，不适用于 TCP。正常 TCP JSON 行协议、健康检查与端口扫描也会出现首行 JSON 与周期小包，单靠端口 `<TCP_CONTACT_PORT>` 或 20 秒周期不足以定性，须叠加「长连接 + 单字节空格 + 换行结尾明文指令 + JSON 回包」与进程/防火墙关联。
- **ATT&CK 回填**：`T1095` Non-Application Layer Protocol（非应用层协议的 C2 通道；原始 TCP socket 承载自定义 JSON 行协议，见 <https://attack.mitre.org/techniques/T1095/>）；`T1071` Application Layer Protocol（按库内 [部署与contact对照.md](部署与contact对照.md) 第 345 行对 TCP 7010 的推断归类，见 <https://attack.mitre.org/techniques/T1071/>）。`T1095` 与 `T1071` 的选用取决于把该明文 JSON 行视作自定义协议还是应用层协议，均以 Command and Control 战术记录；库内 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 覆盖 dnscat2、Malleable profile 与 TLS 指纹，尚无 Caldera TCP 专用成品规则，专用规则名与阈值**写卡时回填**。

## 清理与回滚

- 程序内正常清理：`Contact.stop()` 取消 `server_task` 与 `op_loop_task`；`start_server` 在 `CancelledError` 中 `server.close()` 与 `await wait_closed()`；`operation_loop` 逐个关闭会话 `writer`；`LabTcpAgent.run` 的 `finally` 关闭测试连接；`JsonlLogger.close()` 关闭日志句柄。端到端模式结束后无残留 LISTEN 与半开会话。
- 异常强制回滚：若外层护栏超时、进程被强杀或握手失败遗留连接，`_run_lab`/`run_lab` 的 `finally` 会先尝试 `contact.stop()`；仍无法回收时只终止自己启动的测试进程并恢复靶场虚拟机快照，不对宿主机执行宽泛 `pkill`。握手失败时本卡已补齐 `writer.close()`，与上游不同。
- 删除测试产物：删除临时保存的 `caldera_tcp_contact.py`、`__pycache__`、`cskf.json`、`cskf.jsonl` 及抓包/日志副本；不提交编译产物、样本二进制、真实凭据与密钥。
- 恢复环境设置：清除当前 shell 临时设置的 `CSKF_CONFIG`、`CSKF_C2_HOST`、`CSKF_TCP_CONTACT_PORT`、`CSKF_AGENT_PAW`、`CSKF_CMD_TEXT`、`CSKF_LOG_FILE`、`CSKF_LOG_LEVEL`（Bash `unset CSKF_CONFIG CSKF_C2_HOST CSKF_TCP_CONTACT_PORT CSKF_AGENT_PAW CSKF_CMD_TEXT CSKF_LOG_FILE CSKF_LOG_LEVEL`；PowerShell 用 `Remove-Item Env:CSKF_*`）；恢复为采集临时添加的防火墙放行规则与 Sysmon 配置。
- 复验方法：执行 `ss -lntup | grep ':<TCP_CONTACT_PORT>\b'`（Windows 用 `netstat -ano | findstr :<TCP_CONTACT_PORT>`）应无对应监听；`pgrep -af caldera_tcp_contact.py` 无本次测试进程；临时目录、配置与日志已删除；`python3 caldera_tcp_contact.py --selftest --log-file -` 仍返回 0 且不产生文件。

## 来源与许可

### 库内文件与上游原文

- 上游原文（Apache Caldera / 原 MITRE Caldera）：[contact_tcp.py](../../Caldera/app/contacts/contact_tcp.py)、[c_tcp_session.py](../../Caldera/app/contacts/utility/c_tcp_session.py)、[contact_svc.py](../../Caldera/app/service/contact_svc.py)、[h_beacon.py](../../Caldera/app/contacts/handles/h_beacon.py)、[c_agent.py](../../Caldera/app/objects/c_agent.py)、[default.yml](../../Caldera/conf/default.yml)、[agents.yml](../../Caldera/conf/agents.yml)、[requirements.txt](../../Caldera/requirements.txt)、[README.md](../../Caldera/README.md)、[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)。
- 上游版本：仓库 `https://github.com/mitre/caldera`（发布页与提交归属为 `https://github.com/apache/caldera`），固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，本库取得日期 2026-12-20；许可为 Apache License 2.0（[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)），出处与范围见 [来源说明](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)，逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)。库内快照未归档 `app/utility/base_world.py` 与 `plugins/sandcat`，`BaseWorld.get_config`/`generate_number`/`encode_string`/`decode_bytes` 与 agent 侧 TCP 实现按本卡内存等价实现复现，精确算法除已核对的调用点外均标注待核实。
- 库内约定与检测资料：[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-81 需求行）、[HTTP接触点服务](HTTP接触点服务.md)、[部署与contact对照](部署与contact对照.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Caldera How to Build Agents | <https://caldera.readthedocs.io/en/latest/How-to-Build-Agents.html> | agent profile 字段、executors、结果字段与接触点注册方式（按同提交卡 [HTTP接触点服务](HTTP接触点服务.md) 第 993 行转引核对，本卡未重新联网） |
| Python `asyncio.start_server` / `StreamReader.read` / `StreamWriter.write` | <https://docs.python.org/3/library/asyncio-stream.html> | `start_server` 回调签名、`read(n)` 收到任意字节即返回、`write` 为缓冲写 |
| RFC 9293 | <https://www.rfc-editor.org/rfc/rfc9293> | TCP 长连接、PSH 与数据流语义（D02 第 8 节基线） |
| MITRE ATT&CK T1095、T1071 | <https://attack.mitre.org/techniques/T1095/> ；<https://attack.mitre.org/techniques/T1071/> | Non-Application Layer Protocol 与 Application Layer Protocol，Command and Control 战术 |

### 许可

本卡文字与 `caldera_tcp_contact.py` 教学实现为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。上游 Caldera 源码摘录与调用链事实版权归 The Apache Software Foundation，按 Apache License 2.0 在卡内引用并保留提交、`LICENSE` 与 `NOTICE` 链接；本卡未修改库内上游原文。示例中的 `127.0.0.1`、`7010`、`labpaw`、`echo lab-ok`、`lab.test`、`123456` 与 JSONL 时间戳均为隔离靶场或虚构值，不含真实 C2 地址、令牌、凭据与密钥。

取得日期：2026-12-23。
