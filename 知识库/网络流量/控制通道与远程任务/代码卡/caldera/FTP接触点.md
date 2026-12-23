# Caldera contact_ftp 接触点（R-C2X-84）
语言/运行时：Python 3.10+（卡内离线自检与回环复现程序仅用标准库；上游 Caldera 服务端要求 Python 3.11+，见库内 README 第 57–64 行；上游 FTP 接触点依赖 `aioftp==0.27.2`） ｜ 平台与架构：Linux/macOS/Windows（卡内程序 asyncio 跨平台；上游服务端按 README 面向 Linux/macOS） ｜ 依赖与版本：库内 Caldera 源码固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`（Apache-2.0，取得 2026-12-20）；对照 `Caldera/app/contacts/contact_ftp.py`（222 行）、`conf/default.yml` 第 8–12 行、`requirements.txt` 第 22 行 `aioftp==0.27.2`；卡内程序仅用 Python 3.10+ 标准库 ｜ 前提与权限：仅已授权本地隔离靶场、回环地址与自建测试 FTP 账号；不暴露公网；监听 1024 以下端口需管理员/root；不启动真实 agent 或执行能力 ｜ 动作：对照 `check_config → Contact.start → set_up_server → FtpHandler(aioftp.Server) → ftp_server → FtpHandler.stor → handle_agent_file` 的文件名分支，复现明文 FTP 控制/被动数据通道上的 `Alive.txt`/`Response.txt`/`Payload.txt`/`Results.txt` 与 `files/<paw>/` 外带落盘 ｜ 占位符：`<FTP_HOST>`、`<FTP_PORT>`、`<FTP_USER>`、`<FTP_PASS>`、`<FTP_ROOT_DIR>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-84，用于离线读懂 Apache Caldera（原 MITRE Caldera）固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b` 的 FTP 服务端接触点 [contact_ftp.py](../../Caldera/app/contacts/contact_ftp.py)：五个 `app.contact.ftp.*` 配置键与 `check_config` 的默认值回填、`aioftp.Server` 的账号与权限、`FtpHandler.stor` 的落盘与转发，以及 `handle_agent_file` 按 `Alive.txt`/`Payload.txt`/`Results.txt`/其他文件名的四条分支。配套给出一个**只用 Python 3.10+ 标准库**的可构建单文件程序 `FTP接触点.py`，在回环地址上自建最小 FTP 服务端与内置客户端，按同一调用链复现固定文件名与 `files/<paw>/` 目录形态，供防守方与学习者对照检测观测（明文 FTP 命令、被动端口、固定文件名与按 `paw` 分目录）。

卡内程序**不导入 Caldera 或 `aioftp`**，不是上游 `contact_ftp.py` 的原样副本，也不提供 Caldera 安装、启动、真实 agent 部署或 ability 执行步骤；`LabContactSvc`/`LabFileSvc` 只是把上游未归档的 `contact_svc.handle_heartbeat`、`file_svc.get_file`/`create_exfil_sub_directory`/`save_file` 接口按行为合同做成内存与本地文件替身，载荷内容是确定性测试字节而非真实载荷。所有示例只用 `<FTP_HOST>`（默认 `127.0.0.1`）、`<FTP_PORT>`、`<FTP_USER>`、`<FTP_PASS>` 与 `<FTP_ROOT_DIR>` 占位符，不写真实域名、公网 IP、令牌、密钥与外部服务地址；`check_config` 的上游默认口令不照抄进本卡配置，密码在靶场运行时注入且只保存在进程内存与未入库的本地配置中。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。证据状态为**文档核对**：逐行阅读库内归档源码与官方文档，未安装 `aioftp`、未启动 Caldera 或 agent、未执行卡内程序的编译或 `--selftest`、未采集实机事件，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **五个配置键与 `check_config` 的静默回填**。`contact_ftp.py` 第 14–23 行定义 `FTP_HOST_PROPERTY='app.contact.ftp.host'`、`FTP_PORT_PROPERTY='app.contact.ftp.port'`、`FTP_DIRECTORY_PROPERTY='app.contact.ftp.server.dir'`、`FTP_USER_PROPERTY='app.contact.ftp.user'`、`FTP_PASS_PROPERTY='app.contact.ftp.pword'`；`Contact.__init__`（第 27–40 行）先调 `check_config()`（第 90–100 行），任一键为空即以 `set_config('main', key, default)` 写回主配置，默认值依次为 `0.0.0.0`、`2222`、`ftp_dir`、演示账号与演示口令（见库内 [default.yml](../../Caldera/conf/default.yml) 第 8–12 行）。易错点：漏配任何一项不会报错，而会静默启用全地址监听与默认演示凭据；因此隔离靶场必须显式写全五项，且 `host` 取 `127.0.0.1` 或隔离网段地址，不用上游默认口令。`directory` 还会被 `.lstrip('/')` 并拼成 `self.home = '/' + self.directory`（第 36–37 行），`FtpHandler` 的本地落盘根则是 `os.path.join(os.getcwd(), user_dir)`（第 113 行），即**虚拟 FTP 根 `/<dir>` 映射到进程工作目录下的 `<dir>`**。

2. **启动链与账号权限**。`Contact.start`（第 42–44 行）调用 `set_up_server()` 再 `await self.ftp_server()`；`set_up_server`（第 50–54 行）用 `setup_ftp_users()`（第 56–85 行）构造 `aioftp.User` 列表后新建 `FtpHandler(aioftp.Server)`；`ftp_server`（第 87–88 行）执行 `await self.server.start(host=self.host, port=self.port)`；`stop`（第 46–48 行）调用 `await self.server.close()`。主账号在 `self.home` 上 `readable=True, writable=True`，匿名账号固定 `home_path='/anon'` 且只读（`/` 均不可读写），主账号 `maximum_connections=256`、匿名 `5`，上下行 `SPEED_LIMIT=1024*1024`、每连接 `SPEED_LIMIT_PER_CONN=100*1024`（第 9–13、67–84 行）。易错点：**匿名只读账号无条件创建**，且 FTP 全程明文无 TLS，不能把该接触点暴露到公网或非隔离网段。

3. **`FtpHandler.stor` 的装饰器与两段式响应**。`stor`（第 116–161 行）带 `@aioftp.ConnectionConditions(login_required, passive_server_started)` 与 `@aioftp.PathPermissions(writable)`，内部 `stor_worker` 再带 `data_connection_made`（`wait=True`、`fail_code='425'`、`fail_info='Can not open data connection'`）与 `@aioftp.worker`。执行顺序：先 `get_paths` 得 `real_path`/`virtual_path`，`split_path = str(virtual_path).split('/')`，`logger.debug('File received: %s' % split_path[-1])`；若 `real_path.parent` 存在则回 `150 data transfer started` 并 `asyncio.create_task` 派生 worker，否则回 `550 path unreachable`。worker 按 `connection.restart_offset` 选 `r+b` 或 `wb` 打开 `real_path`，流式累积 `bytes_obj`，随后 `await self.handle_agent_file(split_path, bytes_obj)`，最后回 `226 data transfer done`。易错点：**上传文件同时落盘又进入 `handle_agent_file`**，检测侧既可见 FTP STOR 数据通道，也可见服务端目录中的该文件。

4. **`handle_agent_file` 的四条文件名分支**（第 163–180 行，按正则严格匹配末段）：`^Alive\.txt$` 解 `json.loads(file_bytes.decode())` → `contact_caldera_server(profile)` → `create_beacon_response(agent, instructions)` → `write_file(paw, 'Response.txt', json.dumps(contents))`；`^Payload\.txt$` 解 JSON → `get_payload_file(profile)`（即 `file_svc.get_file(profile)`）→ 仅当 `file_path is not None` 时 `write_file(profile.get('paw'), profile.get('file'), str(contents))`；`^Results\.txt$` 解 JSON → 只调 `contact_caldera_server(profile)` 提交心跳，不生成 `Response.txt`；其余文件名取 `paw = split_file_path[-2]`、`filename = split_file_path[-1]` → `submit_uploaded_file(paw, filename, file_bytes)`。易错点：分支按**文件名而非路径**决定；若把上传文件直接传到虚拟根而非 `<paw>/` 子目录，`split_file_path[-2]` 会取到目录名或根路径片段，外带目录归属随之出错。

5. **心跳入口与响应字段**。`contact_caldera_server`（第 182–186 行）取 `paw = profile.get('paw')`、写回 `profile['paw']`、置 `profile['contact'] = profile.get('contact', 'ftp')`，再 `await self.contact_svc.handle_heartbeat(**profile)`；上游 `contact_svc.py` 第 57–93 行据此清洗 `paw`（`_sanitize_paw` 仅保留 `\w`、`.`、`-`）、保存 `results`、注册/更新 agent 并取指令。`create_beacon_response`（第 188–197 行）组装 `paw`、`sleep=await agent.calculate_sleep()`、`watchdog`、`instructions=json.dumps([json.dumps(i.display) for i in instructions])`（两层 JSON 编码），且当 `agent.pending_contact != agent.contact` 时附加 `new_contact` 并记 DEBUG 日志。与 HTTP 接触点（[HTTP接触点服务.md](HTTP接触点服务.md)）一致，`sleep` 来自 `agents.yml` 的 `sleep_min`/`sleep_max` 区间随机，**没有 D02 的百分比 `jitter` 字段**，也没有令牌鉴权或 `encryption` 字段。

6. **`write_file` 与 `submit_uploaded_file` 的落盘差异**。`write_file`（第 199–209 行）在 `self.ftp_server_dir`（`<cwd>/<user_dir>`）下按 `paw` 建子目录，写 `Response.txt` 或 `Payload.txt` 指定的文件名，`IOError` 时仅 `logger.error('Failed to write file %s for paw %s', file_name, paw)`，不向上抛异常；`submit_uploaded_file`（第 214–218 行）先把 `paw` 经 `os.path.normpath('/' + paw).lstrip('/')` 规整为 `created_dir`，再调 `file_svc.create_exfil_sub_directory(dir_name=created_dir)` 与 `file_svc.save_file(filename, data, saveto_dir)`，日志记 `Uploaded file: %s/%s`。易错点：**两条路径落在不同根目录**——前者是 FTP 虚拟根下的 `<paw>/`，后者是 `file_svc` 的外带目录（上游默认 `exfil_dir: /tmp/caldera`，见 `default.yml` 第 31 行）；`files/<paw>/` 是外带目录按 `paw` 分目录的形态，不是 `ftp_dir/<paw>/`。上游 `write_file` 未对 `paw` 做路径穿越校验，卡内程序在对应函数里加了白名单清洗并注明差异。

7. **与库内未归档组件的边界**。`app/utility/base_world.py`（`BaseWorld.get_config`/`set_config`/`create_logger`/`jitter`）、`app/service/file_svc.py`（`get_file`/`create_exfil_sub_directory`/`save_file`）与 `aioftp` 源码均未在库内快照归档；本卡对它们的引用只到 `contact_ftp.py` 中出现的调用签名与 [default.yml](../../Caldera/conf/default.yml) 的默认值，不推断其内部实现。`contact_svc.handle_heartbeat` 的注册/结果/指令逻辑可在库内 [contact_svc.py](../../Caldera/app/service/contact_svc.py) 第 57–93 行核对。

8. **与自研 D03/D04 的差异及检测口径**。FTP 接触点没有 D03 的 `v`/`type`/`sid`/`tid`/`seq`/`total` 信封，也没有 D04 的 `/register`、`/poll`、`/result` 端点或 `Authorization` 头；传输是 RFC 959 明文 FTP 控制通道 + 被动模式数据通道，消息边界由 `Alive.txt`/`Response.txt`/`Payload.txt`/`Results.txt` 与 `<paw>/` 目录约定承担。ATT&CK 回填 `T1071.002`（Application Layer Protocol: File Transfer Protocols，Command and Control，见 <https://attack.mitre.org/techniques/T1071/002/>）；若使用非默认控制端口可另记 `T1571`，本卡不固定非标准端口。库内检测映射见 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 58 行，成品规则名与阈值**写卡时回填**、未实测。

## 配置、占位符与日志

本卡只列用到的五个占位符（对应上游 `app.contact.ftp.*` 五个键）。卡内程序按 D02 第 2、3、6 节四层注入：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译/内置默认；配置文件入口按 `--config` > `CSKF_CONFIG` > `./cskf.json`，显式指定但不存在退出 1（`E_ARG`）。上游 Caldera 的 `conf/local.yml` 用 `app.contact.ftp.host` 等点分键，两者通过下表映射；`check_config` 缺失回填的语义在卡内程序里改为**密码必填、其余取回环安全默认**，避免静默启用默认口令。

| 占位符 | D02/本卡类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 上游 Caldera 配置键与默认值（`contact_ftp.py` L14–23） | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<FTP_HOST>` | host，默认 `127.0.0.1`；仅回环或隔离私网 | `ftp_host` | `CSKF_FTP_HOST` | `--ftp-host` | `app.contact.ftp.host`，默认 `0.0.0.0` | FTP 控制通道监听/连接地址 |
| `<FTP_PORT>` | uint16，默认 `2222`；范围 1–65535 | `ftp_port` | `CSKF_FTP_PORT` | `--ftp-port` | `app.contact.ftp.port`，默认 `2222` | FTP 控制通道监听/连接端口 |
| `<FTP_USER>` | string，默认 `cskf_ftp_user`；1–64 字符 | `ftp_user` | `CSKF_FTP_USER` | `--ftp-user` | `app.contact.ftp.user`，默认演示账号 | 主读写账号名 |
| `<FTP_PASS>` | secret，无默认（必填）；仅运行时注入，不入库、不写日志 | `ftp_pass` | `CSKF_FTP_PASS` | `--ftp-pass` | `app.contact.ftp.pword`，默认演示口令 | 主账号口令；只在内存与未入库本地配置中 |
| `<FTP_ROOT_DIR>` | path，默认 `./ftp_dir`；不得含 `..` 越出工作目录 | `ftp_root_dir` | `CSKF_FTP_ROOT_DIR` | `--ftp-root-dir` | `app.contact.ftp.server.dir`，默认 `ftp_dir` | 虚拟根 `/<dir>` 对应的本地目录，也是 `<paw>/` 与 `files/<paw>/` 的父目录 |

Caldera 侧 `conf/local.yml`（或 `conf/default.yml` 覆盖）的对应片段形如 `app.contact.ftp.host: 127.0.0.1`、`app.contact.ftp.port: <FTP_PORT>`、`app.contact.ftp.server.dir: <FTP_ROOT_DIR>`、`app.contact.ftp.user: <FTP_USER>`、`app.contact.ftp.pword: <FTP_PASS>`；五项必须同时显式配置，否则 `check_config` 会回填 `0.0.0.0` 与演示账号口令。`<FTP_PASS>` 不建议放在命令行（进程列表可见），靶场优先用 `CSKF_FTP_PASS` 或临时不可入库配置文件。

隔离靶场 `cskf.json` 示例（仅本卡字段，`ftp_pass` 留空表示由 `CSKF_FTP_PASS` 运行时注入；不含真实口令）：

```json
{
  "ftp_host": "127.0.0.1",
  "ftp_port": 2222,
  "ftp_user": "cskf_ftp_user",
  "ftp_pass": "",
  "ftp_root_dir": "./ftp_dir",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`ftp_host` 只取回环或隔离私网，`ftp_pass` 由环境变量注入，测试后删除配置与临时目录，不提交入库。
检测/噪声：读取配置文件不产生目标侧动作；`config.loaded` 只记合并后的主机、端口、根目录与日志级别，不打印口令或载荷内容。

`stderr` 日志按 D02 第 4 节输出 JSON Lines：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `contact_ftp_lab`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`ftp.server.started`、`ftp.session.open`、`ftp.cmd`、`ftp.stor`、`ftp.agent.file`、`ftp.beacon.response`、`ftp.payload.response`、`ftp.results.accepted`、`ftp.exfil.saved`、`ftp.file.written`、`ftp.file.error`、`ftp.session.closed`、`ftp.server.stopped`、`selftest.ok`、`fatal`。

一条虚构的成功流程日志示例（时间戳与端口为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"contact_ftp_lab","event":"ftp.server.started","session_id":"","task_id":"","rc":0,"msg":"FTP contact listening","remote_addr":"127.0.0.1:2222"}
{"ts":"2026-12-22T08:00:01.240Z","level":"INFO","component":"contact_ftp_lab","event":"ftp.stor","session_id":"","task_id":"","rc":0,"msg":"STOR Alive.txt accepted","bytes":96}
{"ts":"2026-12-22T08:00:01.245Z","level":"INFO","component":"contact_ftp_lab","event":"ftp.beacon.response","session_id":"","task_id":"","rc":0,"msg":"Response.txt written for paw","bytes":184}
{"ts":"2026-12-22T08:00:02.130Z","level":"INFO","component":"contact_ftp_lab","event":"ftp.exfil.saved","session_id":"","task_id":"","rc":0,"msg":"uploaded file saved under files/paw","bytes":32}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；口令、载荷字节与 `paw` 原值不写入 `msg`，需要定位时只记长度与文件名。

| 退出码 | 短码 | 触发场景（卡内程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；`--demo` 完成五类文件交互并停止本地监听；非 demo 模式收到 `Ctrl+C` 正常关闭监听 |
| 1 | `E_ARG` | 未知参数或缺值；`<FTP_PORT>` 越界；`<FTP_HOST>` 非回环/隔离私网；`<FTP_USER>`/`<FTP_PASS>` 缺失或非法；`<FTP_ROOT_DIR>` 含 `..` 越出工作目录；显式 `--config` 不存在 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 绑定 `<FTP_HOST>:<FTP_PORT>` 失败、被动数据连接建立失败或收发断开（`E_NET`）；等待数据通道超时（`E_TIMEOUT`）；未预期异常（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | JSON 语法错误、BOM、非 UTF-8、顶层非对象或超 1 MiB（`E_JSON`）；字段类型不符、虚拟路径非法、未知 FTP 命令序列或载荷路径越界（`E_VERIFY`）；`Alive.txt`/`Payload.txt`/`Results.txt` 缺 `paw` 或字段结构不符（`E_FRAME`） |
| 4 | `E_PERM` | `<FTP_ROOT_DIR>`、`<paw>/` 子目录或外带目录创建/写入被拒；登录口令不匹配（按 D02 归权限不足） |

构建：`python3 -m py_compile FTP接触点.py`（Python 3.10+ 标准库，无需第三方包；`aioftp==0.27.2` 仅作上游对照，不安装、不入卡）。
校验：`python3 FTP接触点.py --selftest`（只读核对四层配置合并、主机与端口校验、文件名路由与响应字段，不监听、不联网、不落盘，退出 0 输出 `selftest ok`）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `FTP接触点.py`。

### 1. 文件头、上游常量映射与日志/错误基础设施

本段给出 `FTP接触点.py` 的导入、与 `contact_ftp.py` 第 9–23 行对应的限额与配置键常量、`CardError` 异常类型，以及 D02 第 4 节的 JSON Lines 日志输出函数。所有日志事件只记录阶段、结果码与长度，绝不包含 `<FTP_PASS>` 或文件内容；`set_log_level` 控制低于阈值的事件不写。

```python
# FTP接触点.py 第 1/11 段：文件头、上游常量映射与日志/错误基础设施
"""Caldera contact_ftp 接触点的本地回环复现程序（R-C2X-84）。

仅用 Python 3.10+ 标准库，在回环地址上自建明文 FTP 服务端与内置客户端，
按 contact_ftp.py 的调用链复现 Alive.txt/Response.txt/Payload.txt/Results.txt
与 files/<paw>/ 外带落盘，供防守方对照检测观测。不导入 Caldera 或 aioftp。
"""
import argparse
import asyncio
import datetime
import json
import os
import re
import secrets
import sys
from pathlib import Path

# 上游 contact_ftp.py L9–13 的限额常量；卡内仅在连接数与匿名只读路径上对齐。
MAX_CONNECTIONS = 256
MAX_ANON_CONNECTIONS = 5
SPEED_LIMIT = 1024 * 1024
SPEED_LIMIT_PER_CONN = 100 * 1024
ANON_HOME_PATH = '/anon'

# 上游 app.contact.ftp.* 五个配置键（contact_ftp.py L14–23），仅作对照声明。
FTP_HOST_PROPERTY = 'app.contact.ftp.host'
FTP_PORT_PROPERTY = 'app.contact.ftp.port'
FTP_DIRECTORY_PROPERTY = 'app.contact.ftp.server.dir'
FTP_USER_PROPERTY = 'app.contact.ftp.user'
FTP_PASS_PROPERTY = 'app.contact.ftp.pword'

# D02 第 2 节的卡内安全默认； FTP_PASS 无默认，必须由运行时注入。
DEFAULTS = {
    'ftp_host': '127.0.0.1',
    'ftp_port': 2222,
    'ftp_user': 'cskf_ftp_user',
    'ftp_pass': '',
    'ftp_root_dir': './ftp_dir',
    'log_level': 'INFO',
}
LOG_LEVELS = {'DEBUG': 10, 'INFO': 20, 'WARN': 30, 'ERROR': 40}
COMPONENT = 'contact_ftp_lab'
MAX_CONFIG_BYTES = 1024 * 1024
MAX_JSON_BODY = 1024 * 1024
CURRENT_LEVEL = 20  # 模块级日志阈值，由 set_log_level 按合并结果设置


class CardError(Exception):
    """受控错误：携带 D02 第 5.1 节退出码（0–4）、E_* 短码与单行说明。"""

    def __init__(self, code, short_code, detail):
        # detail 只写可迁移原因，禁止包含口令、令牌或文件内容
        super().__init__(detail)
        self.code = code
        self.short_code = short_code
        self.detail = detail


def set_log_level(level_name):
    """按 D02 第 4 节设置日志过滤阈值；非法枚举调用方须先退出 1。"""
    global CURRENT_LEVEL
    CURRENT_LEVEL = LOG_LEVELS[level_name]


def utc_timestamp():
    """返回 RFC 3339 UTC 毫秒时间戳，带 Z；用于所有 JSON Lines 日志的 ts 字段。"""
    now = datetime.datetime.now(datetime.timezone.utc)
    return now.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def emit_log(level, event, msg, rc=0, err=None, remote_addr=None, nbytes=None, duration_ms=None):
    """向 stderr 写一行 D02 JSON Lines 日志；低于 CURRENT_LEVEL 的事件直接丢弃。"""
    if LOG_LEVELS[level] < CURRENT_LEVEL:
        return
    # 固定字段每行必出，session_id/task_id 在无 Caldera 会话上下文时为空串
    record = {
        'ts': utc_timestamp(),
        'level': level,
        'component': COMPONENT,
        'event': event,
        'session_id': '',
        'task_id': '',
        'rc': rc,
        'msg': str(msg).replace('\n', ' ')[:256],
    }
    # 可选字段只在有值时加入，不写 null 占位
    if err:
        record['err'] = err
    if remote_addr:
        record['remote_addr'] = remote_addr
    if nbytes is not None:
        record['bytes'] = int(nbytes)
    if duration_ms is not None:
        record['duration_ms'] = int(duration_ms)
    sys.stderr.write(json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n')
    sys.stderr.flush()
```
条件：见卡头前提；本段只定义常量与输出函数，不监听、不落盘、不读取凭据。
检测/噪声：无独立网络或文件行为；仅当调用方触发 `emit_log` 时向 `stderr` 追加单行 JSON，不写 `<FTP_PASS>` 原文。

### 2. 命令行解析、四层配置合并与校验

本段实现 `parse_args`、`load_json_file`、`merge_config`、`validate_config` 与 `check_config`。合并顺序为命令行 > `CSKF_*` > JSON 字段 > `DEFAULTS`；`check_config` 对应上游第 90–100 行的缺失回填语义，但把密码例外为必填项。主机校验只接受回环与隔离私网字面量，根目录禁止 `..` 越出工作目录，避免靶场误开放或误写。

```python
# FTP接触点.py 第 2/11 段：命令行解析、四层配置合并与校验
def parse_args(argv):
    """解析卡内命令行选项；未知参数由 argparse 触发 SystemExit(2)，由 main 转为退出 1。"""
    parser = argparse.ArgumentParser(description='Caldera contact_ftp 回环复现（R-C2X-84）')
    parser.add_argument('--config', help='JSON 配置文件路径（--config > CSKF_CONFIG > ./cskf.json）')
    parser.add_argument('--ftp-host', help='覆盖 <FTP_HOST>')
    parser.add_argument('--ftp-port', type=int, help='覆盖 <FTP_PORT>')
    parser.add_argument('--ftp-user', help='覆盖 <FTP_USER>')
    parser.add_argument('--ftp-pass', help='覆盖 <FTP_PASS>；靶场建议改用 CSKF_FTP_PASS')
    parser.add_argument('--ftp-root-dir', help='覆盖 <FTP_ROOT_DIR>')
    parser.add_argument('--log-level', choices=sorted(LOG_LEVELS), help='覆盖日志级别')
    parser.add_argument('--selftest', action='store_true', help='只读配置与路由自检，不监听不落盘')
    parser.add_argument('--demo', action='store_true', help='启动本地 FTP 并跑一遍回环文件交互后退出')
    return parser.parse_args(argv)


def load_json_file(path, explicit):
    """读取 UTF-8 JSON 配置；显式指定路径不存在退出 1，语法或顶层错误退出 3。"""
    cfg_path = Path(path)
    if not cfg_path.exists():
        if explicit:
            raise CardError(1, 'E_ARG', 'explicit config not found')
        return {}
    try:
        raw = cfg_path.read_bytes()
        if len(raw) > MAX_CONFIG_BYTES:
            raise CardError(3, 'E_JSON', 'config exceeds 1 MiB')
        if raw.startswith(b'\xef\xbb\xbf'):
            raise CardError(3, 'E_JSON', 'UTF-8 BOM not allowed')
        data = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CardError(3, 'E_JSON', 'config parse failed: %s' % type(exc).__name__)
    if not isinstance(data, dict):
        raise CardError(3, 'E_JSON', 'config top level must be object')
    return data


def merge_config(args, environ):
    """按命令行 > CSKF_* > JSON 字段 > DEFAULTS 合并，返回最终配置字典。"""
    explicit = bool(args.config or environ.get('CSKF_CONFIG'))
    config_path = args.config or environ.get('CSKF_CONFIG') or './cskf.json'
    file_cfg = load_json_file(config_path, explicit)
    merged = dict(DEFAULTS)
    # 第二层：JSON 字段只取本卡用到的键，未知字段忽略且不打印其值
    for key in DEFAULTS:
        if key in file_cfg and file_cfg[key] is not None:
            merged[key] = file_cfg[key]
    # 第三层：CSKF_* 环境变量；空串视为未设置，避免覆盖已有值
    for key in DEFAULTS:
        env_value = environ.get('CSKF_' + key.upper())
        if env_value:
            merged[key] = env_value
    # 第四层：命令行显式值优先，--ftp-port 已由 argparse 转为整数
    for key in DEFAULTS:
        cli_value = getattr(args, key, None)
        if cli_value is not None and cli_value != '':
            merged[key] = cli_value
    return merged


def check_config(cfg):
    """模拟上游 check_config 的缺失回填；密码不设默认，缺失时显式报错。"""
    for key in ('ftp_host', 'ftp_port', 'ftp_user', 'ftp_root_dir'):
        if cfg.get(key) in (None, ''):
            cfg[key] = DEFAULTS[key]
    if cfg.get('ftp_pass') in (None, ''):
        raise CardError(1, 'E_ARG', 'E_ARG: FTP_PASS must be injected at runtime')
    return cfg


def validate_config(cfg):
    """校验最终配置的类型、范围、隔离网段与目录边界；失败按 D02 返回 1 或 3。"""
    host = cfg['ftp_host']
    if not isinstance(host, str) or not re.fullmatch(r'[A-Za-z0-9.:]+', host):
        raise CardError(1, 'E_ARG', 'E_ARG: invalid ftp_host format')
    # 只允许回环与 RFC 1918 私网，阻断把靶场服务暴露到公网的误配置
    isolated = (host in {'127.0.0.1', '::1', 'localhost'}
                or host.startswith('10.')
                or host.startswith('192.168.')
                or (host.startswith('172.') and host.split('.')[1].isdigit()
                    and 16 <= int(host.split('.')[1]) <= 31))
    if not isolated:
        raise CardError(1, 'E_ARG', 'E_ARG: ftp_host must be loopback or isolated private')
    try:
        port = int(cfg['ftp_port'])
    except (TypeError, ValueError):
        raise CardError(3, 'E_VERIFY', 'E_VERIFY: ftp_port must be decimal integer')
    if not 1 <= port <= 65535:
        raise CardError(1, 'E_ARG', 'E_ARG: ftp_port out of range')
    cfg['ftp_port'] = port
    for key in ('ftp_user', 'ftp_pass'):
        if not isinstance(cfg[key], str) or not 1 <= len(cfg[key]) <= 256:
            raise CardError(1, 'E_ARG', 'E_ARG: invalid %s' % key)
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', cfg['ftp_user']):
        raise CardError(1, 'E_ARG', 'E_ARG: ftp_user contains unsupported characters')
    root = Path(cfg['ftp_root_dir'])
    if '..' in root.parts or len(str(root)) > 260:
        raise CardError(1, 'E_ARG', 'E_ARG: ftp_root_dir escapes working directory')
    cfg['ftp_root_dir'] = str(root)
    if cfg['log_level'] not in LOG_LEVELS:
        raise CardError(1, 'E_ARG', 'E_ARG: log_level not in enum')
    return cfg
```
条件：见卡头前提；`--demo` 与 `--selftest` 互斥时不重复启动服务端；`CSKF_FTP_PASS` 未设置且 JSON 中 `ftp_pass` 为空则退出 1（`E_ARG`）。
检测/噪声：无独立行为，随主流程（`config.loaded`）触发；错误分支的 `msg` 只写字段名与原因，不含 `<FTP_PASS>` 值。

### 3. 本地 ContactSvc 与 FileSvc 替身

上游 `contact_svc.handle_heartbeat`、`file_svc.get_file`/`create_exfil_sub_directory`/`save_file` 未归档，本段按 `contact_ftp.py` 的调用合同提供最小替身：`LabAgent` 保存 `paw`/`watchdog`/`sleep` 与待切换接触点；`LabContactSvc.handle_heartbeat` 复现 `_sanitize_paw`、结果收集与指令返回；`LabFileSvc` 在隔离根目录内生成确定性测试载荷与 `files/<paw>/` 外带目录。所有路径入参都做白名单清洗，防止 `<paw>` 含 `/` 或 `..` 越界。

```python
# FTP接触点.py 第 3/11 段：本地 ContactSvc 与 FileSvc 替身
class LabAgent:
    """心跳响应所需的最小 agent 状态；对应 c_agent.py 的 paw/watchdog/sleep 字段。"""

    def __init__(self, paw, contact='ftp', sleep_min=30, sleep_max=60, watchdog=0):
        # paw 已由 handle_heartbeat 清洗；watchdog=0 表示失联不自杀（上游文档语义）
        self.paw = paw
        self.contact = contact
        self.sleep_min = sleep_min
        self.sleep_max = sleep_max
        self.watchdog = watchdog
        self.pending_contact = contact

    async def calculate_sleep(self):
        """返回下一次心跳前的整数秒数；取区间中位数以保持复现确定性。"""
        return (self.sleep_min + self.sleep_max) // 2


class LabContactSvc:
    """contact_svc.handle_heartbeat 的行为替身：注册 agent、收结果、发指令。"""

    def __init__(self):
        self.agents = {}

    async def handle_heartbeat(self, **profile):
        """清洗 paw 并返回 (agent, instructions)；results 非空时仅提交不派发指令。"""
        paw = profile.get('paw') or ('paw' + secrets.token_hex(3))
        paw = re.sub(r'[^\w.\-]', '', str(paw))  # 对齐 contact_svc.py L112 的 _sanitize_paw
        if not paw:
            raise CardError(3, 'E_FRAME', 'E_FRAME: empty paw after sanitize')
        agent = self.agents.get(paw)
        if agent is None:
            # 首次心跳按 agents.yml 的默认区间与 watchdog 注册新 agent
            agent = LabAgent(paw, profile.get('contact', 'ftp'))
            self.agents[paw] = agent
        else:
            # 后续心跳更新 contact 与 watchdog，保持 pending_contact  untouched
            agent.contact = profile.get('contact', agent.contact)
            agent.watchdog = int(profile.get('watchdog', agent.watchdog))
        results = profile.get('results') or []
        if not isinstance(results, list):
            raise CardError(3, 'E_FRAME', 'E_FRAME: results must be list')
        if results:
            # Results.txt 只提交心跳与结果，不返回新指令（对齐 contact_svc.py L75–76）
            return agent, []
        return agent, []


class LabFileSvc:
    """file_svc 的行为替身：生成确定性测试载荷并在隔离根下保存外带文件。"""

    def __init__(self, root_dir):
        # 外带目录与 FTP 虚拟根共用同一个一次性靶场根目录，便于统一清理
        self.root = Path(root_dir).resolve()
        self.exfil_root = self.root / 'files'

    def _safe_child(self, base, name):
        """把文件名或 paw 规整为单层安全片段，拒绝路径穿越。"""
        raw = str(name)
        if '/' in raw or '\\' in raw or raw.startswith('.'):
            raise CardError(3, 'E_VERIFY', 'E_VERIFY: unsafe path segment')
        if not raw or not re.fullmatch(r'[A-Za-z0-9_.-]+', raw):
            raise CardError(3, 'E_VERIFY', 'E_VERIFY: unsafe path segment')
        return base / raw

    async def get_file(self, payload_dict):
        """模拟 get_file：返回 (路径, 确定性测试字节, 显示名)；缺 file 字段返回 None。"""
        name = payload_dict.get('file')
        if not name:
            return None, b'', ''
        safe_name = self._safe_child(self.root, name).name
        # 只生成自重确定性演示字节，不含可执行代码或真实载荷
        body = ('CSKF-LAB-DEMO-PAYLOAD:' + safe_name).encode('utf-8')
        return safe_name, body, safe_name

    async def create_exfil_sub_directory(self, dir_name):
        """按 paw 创建 files/<paw>/ 外带子目录，返回相对路径字符串。"""
        paw_dir = self._safe_child(self.exfil_root, dir_name)
        paw_dir.mkdir(parents=True, exist_ok=True)
        return os.path.join('files', paw_dir.name)

    async def save_file(self, filename, data, saveto_dir):
        """把上传字节写入 files/<paw>/<filename>；返回落盘路径。"""
        target = self._safe_child(self.root / saveto_dir, filename)
        target.write_bytes(data)
        return target
```
条件：见卡头前提；`LabContactSvc` 不连接管理面、不执行 ability，`LabFileSvc` 仅在 `<FTP_ROOT_DIR>` 内写文件，路径越界退出 3（`E_VERIFY`）。
检测/噪声：无独立网络行为；首次心跳在进程内存中建立 `paw` 记录，`Results.txt` 与外带上传会在 `<FTP_ROOT_DIR>/files/<paw>/` 下产生文件，属主流程的一部分。

### 4. `write_file` 与 `FtpHandler` 初始化

本段对应上游 `_check_ftp_server_dir`（第 220–222 行）、`FtpHandler.__init__`（第 104–114 行）与 `write_file`（第 199–209 行）。`write_file` 按 `paw` 在 FTP 虚拟根下建子目录并写入 `Response.txt` 或载荷文件；`IOError` 只记 ERROR 日志不中断 FTP 会话，与上游一致。差异是本卡对 `paw` 增加白名单清洗，阻断上游 `os.path.join(self.ftp_server_dir, paw)` 可能带来的路径穿越。

```python
# FTP接触点.py 第 4/11 段：write_file 与 FtpHandler 初始化
def safe_paw(paw):
    """清洗 paw 为单层目录片段；空值、分隔符或越界字符退出 3（E_VERIFY）。"""
    raw = str(paw)
    if '/' in raw or '\\' in raw or raw.startswith('.'):
        raise CardError(3, 'E_VERIFY', 'E_VERIFY: invalid paw for directory')
    if not raw or not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', raw):
        raise CardError(3, 'E_VERIFY', 'E_VERIFY: invalid paw for directory')
    return raw


class FtpHandler:
    """对应上游 FtpHandler(aioftp.Server)：持有服务依赖、FTP 根目录与活动会话。"""

    def __init__(self, contact_svc, file_svc, host, port, username, password, user_dir):
        # 与上游 L104–114 的字段一一对应；卡内用 asyncio.start_server 代替 aioftp.Server
        self.contact_svc = contact_svc
        self.file_svc = file_svc
        self.host = host
        self.port = port
        self.login = username
        self.pword = password
        self.ftp_server_dir = os.path.join(os.getcwd(), user_dir)
        self.server = None
        self.sessions = set()
        self._check_ftp_server_dir()

    def _check_ftp_server_dir(self):
        """确保 FTP 虚拟根对应的本地目录存在；创建失败按权限错误退出 4。"""
        try:
            os.makedirs(self.ftp_server_dir, exist_ok=True)
        except OSError as exc:
            raise CardError(4, 'E_PERM', 'E_PERM: cannot create ftp root: %s' % type(exc).__name__)

    def setup_ftp_users(self):
        """返回主读写账号与匿名只读账号的权限表，对齐上游 setup_ftp_users。"""
        # 上游主账号 home 为 /<dir>；本卡把虚拟根 / 直接映射到 <ftp_server_dir>
        home = '/'
        return {
            self.login: {
                'password': self.pword,
                'home': home,
                'readable': True,
                'writable': True,
                'maximum_connections': MAX_CONNECTIONS,
                'speed_limit': SPEED_LIMIT,
                'speed_limit_per_connection': SPEED_LIMIT_PER_CONN,
            },
            'anonymous': {
                'password': '',
                'home': ANON_HOME_PATH,
                'readable': True,
                'writable': False,
                'maximum_connections': MAX_ANON_CONNECTIONS,
                'speed_limit': SPEED_LIMIT,
                'speed_limit_per_connection': SPEED_LIMIT_PER_CONN,
            },
        }

    def write_file(self, paw, file_name, contents):
        """按 paw 建子目录并写 Response.txt/载荷文件；IOError 仅记日志不抛出。"""
        try:
            agent_dir_path = os.path.join(self.ftp_server_dir, safe_paw(paw))
            if not os.path.exists(agent_dir_path):
                os.makedirs(agent_dir_path, exist_ok=True)
            file_path = os.path.join(agent_dir_path, os.path.basename(file_name))
            with open(file_path, 'w+', encoding='utf-8') as handle:
                handle.write(contents)
            emit_log('DEBUG', 'ftp.file.written', 'File written to agent directory',
                     nbytes=len(contents.encode('utf-8')))
        except (IOError, OSError, CardError) as exc:
            # 与上游 L208–209 一致：只写错误日志，不中断当前 FTP 数据通道
            emit_log('ERROR', 'ftp.file.error', 'Failed to write file for paw',
                     rc=4, err='E_PERM: %s' % type(exc).__name__)
```
条件：见卡头前提；`<FTP_ROOT_DIR>` 必须可写，否则建目录阶段退出 4（`E_PERM`）；`write_file` 内的 `IOError` 与非法 `paw` 只记日志，不关闭 FTP 会话。
检测/噪声：`ftp.file.written` 与 `ftp.file.error` 对应 `<FTP_ROOT_DIR>/<paw>/` 下的文件新增或写入失败；该目录与上游 `ftp_dir/<paw>/` 形态一致。

### 5. `handle_agent_file` 四条分支、心跳响应与服务端启动

本段是 `FtpHandler` 类方法的续段，逐条对应上游 `handle_agent_file`（第 163–180 行）、`contact_caldera_server`（第 182–186 行）、`create_beacon_response`（第 188–197 行）、`get_payload_file`（第 211–212 行）、`submit_uploaded_file`（第 214–218 行）以及 `start`/`ftp_server`/`stop`。所有 JSON 正文先经 `_decode_agent_json` 检查 UTF-8、BOM、大小与顶层对象，避免非法心跳触发未捕获异常。

```python
# FTP接触点.py 第 5/11 段：handle_agent_file 四条分支、心跳响应与服务端启动
    @staticmethod
    def _decode_agent_json(file_bytes):
        """解码 Alive/Payload/Results 的 JSON 正文；非法编码或结构按 D02 退出 3。"""
        if len(file_bytes) > MAX_JSON_BODY:
            raise CardError(3, 'E_FRAME', 'E_FRAME: JSON body exceeds 1 MiB')
        try:
            profile = json.loads(file_bytes.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CardError(3, 'E_JSON', 'E_JSON: invalid agent file: %s' % type(exc).__name__)
        if not isinstance(profile, dict):
            raise CardError(3, 'E_JSON', 'E_JSON: agent file top level must be object')
        return profile

    async def handle_agent_file(self, split_file_path, file_bytes):
        """对应上游 L163–180：按虚拟路径末段的文件名把上传字节分到四条处理路径。"""
        filename = split_file_path[-1] if split_file_path else ''
        emit_log('DEBUG', 'ftp.agent.file', 'dispatch uploaded file', nbytes=len(file_bytes))
        if re.match(r'^Alive\.txt$', filename):
            # 心跳分支：解 JSON → contact_svc.handle_heartbeat → 写 Response.txt
            profile = self._decode_agent_json(file_bytes)
            agent, instructions = await self.contact_caldera_server(profile)
            paw, contents = await self.create_beacon_response(agent, instructions)
            self.write_file(paw, 'Response.txt', json.dumps(contents))
            emit_log('INFO', 'ftp.beacon.response', 'Response.txt written for paw',
                     nbytes=len(json.dumps(contents).encode('utf-8')))
        elif re.match(r'^Payload\.txt$', filename):
            # 载荷分支：file_svc.get_file 成功后按 profile['file'] 名称写回测试载荷
            profile = self._decode_agent_json(file_bytes)
            file_path, contents, _display = await self.get_payload_file(profile)
            if file_path is not None:
                self.write_file(profile.get('paw'), profile.get('file'), str(contents))
                emit_log('INFO', 'ftp.payload.response', 'payload file written',
                         nbytes=len(contents))
        elif re.match(r'^Results\.txt$', filename):
            # 结果分支：只提交心跳与 results，不生成 Response.txt（上游 L174–176）
            profile = self._decode_agent_json(file_bytes)
            await self.contact_caldera_server(profile)
            emit_log('INFO', 'ftp.results.accepted', 'Results.txt heartbeat submitted',
                     nbytes=len(file_bytes))
        else:
            # 外带分支：按虚拟路径倒数第二段取 paw，交 file_svc 存到 files/<paw>/
            paw = split_file_path[-2] if len(split_file_path) >= 2 else ''
            await self.submit_uploaded_file(paw, filename, file_bytes)

    async def contact_caldera_server(self, profile):
        """对应上游 L182–186：补齐 paw 与 contact 后调用 contact_svc.handle_heartbeat。"""
        paw = profile.get('paw')
        profile['paw'] = paw
        profile['contact'] = profile.get('contact', 'ftp')
        return await self.contact_svc.handle_heartbeat(**profile)

    async def create_beacon_response(self, agent, instructions):
        """对应上游 L188–197：组装 Response.txt 的 paw/sleep/watchdog/instructions。"""
        response = dict(
            paw=agent.paw,
            sleep=await agent.calculate_sleep(),
            watchdog=agent.watchdog,
            instructions=json.dumps([json.dumps(i.display) for i in instructions]),
        )
        # 仅当待切换接触点与当前不同才附加 new_contact，与上游 L193–196 一致
        if agent.pending_contact != agent.contact:
            response['new_contact'] = agent.pending_contact
            emit_log('DEBUG', 'ftp.beacon.response', 'pending contact switch signalled')
        return agent.paw, response

    async def get_payload_file(self, payload_dict):
        """对应上游 L211–212：代理 file_svc.get_file，返回三元组。"""
        return await self.file_svc.get_file(payload_dict)

    async def submit_uploaded_file(self, paw, filename, data):
        """对应上游 L214–218：按 paw 建外带子目录并保存上传字节。"""
        created_dir = os.path.normpath('/' + str(paw)).lstrip('/')
        saveto_dir = await self.file_svc.create_exfil_sub_directory(dir_name=created_dir)
        await self.file_svc.save_file(filename, data, saveto_dir)
        emit_log('INFO', 'ftp.exfil.saved', 'uploaded file saved under files/paw',
                 nbytes=len(data))

    async def start(self):
        """对应上游 Contact.start/ftp_server：绑定 host:port 启动 asyncio TCP 服务端。"""
        try:
            self.server = await asyncio.start_server(self.accept, self.host, self.port)
        except OSError as exc:
            raise CardError(2, 'E_NET', 'E_NET: bind failed: %s' % type(exc).__name__)
        emit_log('INFO', 'ftp.server.started', 'FTP contact listening',
                 remote_addr='%s:%d' % (self.host, self.port))

    async def stop(self):
        """对应上游 Contact.stop：关闭监听与全部活动会话。"""
        if self.server:
            self.server.close()
            await self.server.wait_closed()
            self.server = None
        for session in list(self.sessions):
            session.writer.close()
        emit_log('INFO', 'ftp.server.stopped', 'FTP contact listener closed')

    async def accept(self, reader, writer):
        """接受一条控制连接并交给 FtpSession；超过 MAX_CONNECTIONS 直接关闭。"""
        peer = writer.get_extra_info('peername')
        remote_addr = '%s:%s' % (peer[0], peer[1]) if peer else ''
        if len(self.sessions) >= MAX_CONNECTIONS:
            writer.close()
            return
        session = FtpSession(self, reader, writer, remote_addr)
        self.sessions.add(session)
        try:
            await session.handle()
        finally:
            self.sessions.discard(session)
```
条件：见卡头前提；`Alive.txt`/`Payload.txt`/`Results.txt` 正文须为 UTF-8 JSON 对象且含 `paw`，否则退出 3（`E_JSON`/`E_FRAME`）；绑定端口失败退出 2（`E_NET`）。
检测/噪声：`ftp.beacon.response` 对应 `<FTP_ROOT_DIR>/<paw>/Response.txt` 写入，`ftp.exfil.saved` 对应 `files/<paw>/` 新增；`ftp.server.started` 的 `remote_addr` 只记本地监听地址与端口。

### 6. FTP 控制会话、登录校验与被动数据通道

`FtpSession` 用标准库 `asyncio` 实现 RFC 959 控制通道的最小命令集，对齐 `contact_ftp.py` 中 `ConnectionConditions.login_required`、`passive_server_started` 与路径可写性要求。本段负责会话初始化、命令分发、`USER`/`PASS`/`TYPE`/`PWD`/`CWD`/`PASV`；`PASV` 在监听主机上绑定临时端口并回复 `227`，被动端口是检测侧的关键观测点。

```python
# FTP接触点.py 第 6/11 段：FTP 控制会话、登录校验与被动数据通道
class FtpSession:
    """单条 FTP 控制连接的状态机；对应 aioftp.Connection 的最小子集。"""

    def __init__(self, handler, reader, writer, remote_addr):
        # 状态字段对应 aioftp 的 login_required / passive_server_started / data_connection
        self.handler = handler
        self.reader = reader
        self.writer = writer
        self.remote_addr = remote_addr
        self.user = None
        self.logged_in = False
        self.data_sock = None
        self.passive_ready = False
        self.virtual_cwd = '/'

    def reply(self, code, info):
        """写一行 RFC 959 应答码与说明；不加额外头，保持明文 FTP 语义。"""
        self.writer.write(('%s %s\r\n' % (code, info)).encode('utf-8'))

    def virtual_to_real(self, virtual_path):
        """把虚拟路径映射到 <ftp_server_dir> 内的真实路径，拒绝越界片段。"""
        parts = [p for p in str(virtual_path).split('/') if p and p != '.']
        if any(p == '..' for p in parts):
            raise CardError(3, 'E_VERIFY', 'E_VERIFY: path traversal rejected')
        return os.path.join(self.handler.ftp_server_dir, *parts)

    async def handle(self):
        """读取控制行并分发；QUIT 或 EOF 结束， finally 中关闭数据与写通道。"""
        self.reply('220', 'CSKF lab FTP contact ready')
        emit_log('DEBUG', 'ftp.session.open', 'control connection opened',
                 remote_addr=self.remote_addr)
        try:
            while True:
                line = await self.reader.readline()
                if not line:
                    break
                if len(line) > 8192:
                    self.reply('500', 'command line too long')
                    continue
                text = line.decode('utf-8', errors='replace').strip()
                parts = text.split(' ', 1)
                cmd = parts[0].upper()
                arg = parts[1].strip() if len(parts) > 1 else ''
                await self.dispatch(cmd, arg)
        except (ConnectionError, OSError):
            # 控制通道对端断开按正常会话结束处理，不升级为致命错误
            emit_log('DEBUG', 'ftp.session.closed', 'control connection reset',
                     remote_addr=self.remote_addr)
        finally:
            if self.data_sock:
                self.data_sock.close()
            self.writer.close()
            emit_log('DEBUG', 'ftp.session.closed', 'control connection closed',
                     remote_addr=self.remote_addr)

    async def dispatch(self, cmd, arg):
        """把 FTP 命令映射到处理函数；未实现命令统一回 502。"""
        table = {
            'USER': self.cmd_user, 'PASS': self.cmd_pass, 'TYPE': self.cmd_type,
            'PWD': self.cmd_pwd, 'CWD': self.cmd_cwd, 'PASV': self.cmd_pasv,
            'STOR': self.cmd_stor, 'RETR': self.cmd_retr,
            'NOOP': self.cmd_noop, 'QUIT': self.cmd_quit,
        }
        emit_log('DEBUG', 'ftp.cmd', 'FTP command received: ' + cmd[:16])
        handler = table.get(cmd)
        if handler is None:
            self.reply('502', 'command not implemented')
            return
        await handler(arg)

    async def cmd_user(self, arg):
        """记录待认证用户名并回 331；unknown user 回 530，不暴露账号列表。"""
        users = self.handler.setup_ftp_users()
        if arg in users:
            self.user = arg
            self.reply('331', 'password required')
        else:
            self.user = None
            self.reply('530', 'unknown user')

    async def cmd_pass(self, arg):
        """校验口令并设置登录态；匿名账号仅允许只读，对齐上游 /anon 权限。"""
        users = self.handler.setup_ftp_users()
        expected = users.get(self.user, {}).get('password')
        if self.user is None or expected is None or not secrets.compare_digest(arg, expected):
            emit_log('WARN', 'ftp.cmd', 'FTP login denied', rc=4,
                     err='E_PERM: credential rejected', remote_addr=self.remote_addr)
            self.reply('530', 'login denied')
            return
        self.logged_in = True
        self.virtual_cwd = '/' + users[self.user]['home'].strip('/')
        self.reply('230', 'user logged in')

    async def cmd_type(self, arg):
        """只接受 ASCII/Image 类型；其余回 504。"""
        if arg.upper() in ('A', 'I', 'A N', 'L 8'):
            self.reply('200', 'type set')
        else:
            self.reply('504', 'type not supported')

    async def cmd_pwd(self, _arg):
        """回显当前虚拟工作目录，供客户端定位 <paw>/ 子目录。"""
        self.reply('257', '"%s" is current directory' % self.virtual_cwd)

    async def cmd_cwd(self, arg):
        """切换虚拟目录，要求目标真实路径存在且位于 FTP 根内。"""
        if not self.logged_in:
            self.reply('530', 'login required')
            return
        virtual = arg if arg.startswith('/') else self.virtual_cwd.rstrip('/') + '/' + arg
        try:
            real = self.virtual_to_real(virtual)
        except CardError:
            self.reply('550', 'path unreachable')
            return
        if os.path.isdir(real):
            self.virtual_cwd = virtual
            self.reply('250', 'directory changed')
        else:
            self.reply('550', 'path unreachable')

    async def cmd_pasv(self, _arg):
        """绑定临时被动端口并回 227；与上游 passive_server_started 条件对应。"""
        if not self.logged_in:
            self.reply('530', 'login required')
            return
        if self.data_sock:
            self.data_sock.close()
        self.data_sock = await asyncio.start_server(
            lambda r, w: None, self.handler.host, 0)
        sock = self.data_sock.sockets[0]
        port = sock.getsockname()[1]
        # 回环IPv4的 227 参数固定按 127,0,0,1 表示，避免 ::1 误拼成 4 段
        ip_parts = [127, 0, 0, 1] if self.handler.host in ('127.0.0.1', '::1', 'localhost') \
            else [int(x) for x in self.handler.host.split('.')]
        self.passive_ready = True
        self.reply('227', 'Entering Passive Mode (%s,%d,%d)' %
                   (','.join(str(x) for x in ip_parts), port // 256, port % 256))
```
条件：见卡头前提；控制通道只监听 `<FTP_HOST>:<FTP_PORT>`，被动端口由系统临时分配；`<FTP_PASS>` 不匹配回 530 并记 WARN，不回显口令。
检测/噪声：明文 FTP `USER`/`PASS`/`PASV`/`CWD` 命令与 `227` 应答中的被动端口、临时数据连接共同构成可观测特征；`ftp.cmd` 只记命令名不记参数值。

### 7. `stor`/`stor_worker` 与 `retr` 数据通道实现

本段对应上游 `FtpHandler.stor`（第 116–161 行）及其内部 `stor_worker`（第 122–147 行）：先检查 `login_required`、`passive_server_started` 与可写路径，父目录存在回 `150` 并转入数据通道，按块累积 `bytes_obj` 后调用 `handle_agent_file`，最后回 `226`；数据通道失败回 `425`，父目录不存在回 `550 path unreachable`。`retr` 供回环客户端读取 `Response.txt` 与载荷文件，匿名账号只读。

```python
# FTP接触点.py 第 7/11 段：stor/stor_worker 与 retr 数据通道实现
    def resolve_path(self, arg):
        """把 STOR/RETR 参数解析为 (真实路径, 虚拟路径, 虚拟路径分段)。"""
        virtual = arg if arg.startswith('/') else self.virtual_cwd.rstrip('/') + '/' + arg
        virtual = '/' + '/'.join(p for p in virtual.split('/') if p and p != '.')
        return self.virtual_to_real(virtual), virtual, virtual.split('/')

    async def _accept_data(self):
        """等待被动数据连接，返回 (reader, writer)；超时回 425 并返回 None。"""
        if not self.data_sock or not self.passive_ready:
            self.reply('425', 'Can not open data connection')
            return None
        try:
            reader, writer = await asyncio.wait_for(self.data_sock.accept(), timeout=10)
        except asyncio.TimeoutError:
            self.reply('425', 'Can not open data connection')
            return None
        return reader, writer

    async def cmd_stor(self, arg):
        """重写 stor：校验登录/被动/可写后回 150，再走 stor_worker 落盘并转发。"""
        if not self.logged_in:
            self.reply('530', 'login required')
            return
        if not self.passive_ready:
            self.reply('425', 'Can not open data connection')
            return
        users = self.handler.setup_ftp_users()
        if not users.get(self.user, {}).get('writable', False):
            self.reply('550', 'path not writable')
            return
        real_path, virtual_path, split_path = self.resolve_path(arg)
        if not os.path.isdir(os.path.dirname(real_path)):
            # 与上游 L158–159 一致：父目录不可达回 550，不进入数据通道
            self.reply('550', 'path unreachable')
            return
        self.reply('150', 'data transfer started')
        await self._stor_worker(real_path, split_path)

    async def _stor_worker(self, real_path, split_path):
        """接收数据通道字节，落盘并调 handle_agent_file；完成回 226。"""
        pair = await self._accept_data()
        if pair is None:
            return
        data_reader, data_writer = pair
        bytes_obj = b''
        try:
            # 与上游 L141–142 的 iter_by_block 对应：按块累积到 bytes_obj
            while True:
                chunk = await asyncio.wait_for(data_reader.read(65536), timeout=10)
                if not chunk:
                    break
                bytes_obj += chunk
            with open(real_path, 'wb') as handle:
                handle.write(bytes_obj)
            await self.handler.handle_agent_file(split_path, bytes_obj)
            self.reply('226', 'data transfer done')
            emit_log('INFO', 'ftp.stor', 'STOR accepted', nbytes=len(bytes_obj))
        except (asyncio.TimeoutError, OSError, CardError) as exc:
            emit_log('ERROR', 'ftp.stor', 'STOR failed', rc=3,
                     err='E_FRAME: %s' % type(exc).__name__, nbytes=len(bytes_obj))
            self.reply('426', 'transfer closed')
        finally:
            data_writer.close()
            self.passive_ready = False

    async def cmd_retr(self, arg):
        """从 FTP 虚拟根读取 Response.txt 或载荷文件；匿名账号只读 /anon。"""
        if not self.logged_in:
            self.reply('530', 'login required')
            return
        users = self.handler.setup_ftp_users()
        if not users.get(self.user, {}).get('readable', False):
            self.reply('550', 'path not readable')
            return
        real_path, _virtual, _split = self.resolve_path(arg)
        if not os.path.isfile(real_path):
            self.reply('550', 'path unreachable')
            return
        pair = await self._accept_data()
        if pair is None:
            return
        _data_reader, data_writer = pair
        try:
            with open(real_path, 'rb') as handle:
                data = handle.read()
            data_writer.write(data)
            await data_writer.drain()
            self.reply('226', 'data transfer done')
            emit_log('DEBUG', 'ftp.retr', 'RETR served', nbytes=len(data))
        finally:
            data_writer.close()
            self.passive_ready = False

    async def cmd_noop(self, _arg):
        """保活空操作，返回 200，便于观察控制通道周期。"""
        self.reply('200', 'noop ok')

    async def cmd_quit(self, _arg):
        """结束控制会话，返回 221 并置 EOF 标志由 handle 循环退出。"""
        self.reply('221', 'bye')
```
条件：见卡头前提；`STOR` 要求登录、已发 `PASV`、父目录存在且账号可写；数据通道超时 10 秒回 `425`（建连）或 `426`（传输）。
检测/噪声：控制通道明文 `STOR <paw>/Alive.txt` 与 `PASV`→`227`→临时端口→`150`/`226` 的序列，以及 `RETR <paw>/Response.txt` 的下行读取，均是可直接抓包复现的 FTP 行为；`Response.txt` 内含 `paw`/`sleep`/`watchdog`/`instructions` 与可选 `new_contact`。

### 8. 回环内置客户端的 FTP 帧辅助

`LoopbackFtpClient` 只连接回环或隔离私网地址，用标准库复现 `PASV`→`227` 解析与 `STOR`/`RETR` 数据通道读写，供 `--demo` 在不安装任何 FTP 客户端或 `aioftp` 的情况下走完调用链。本段只实现协议辅助，不构造心跳或业务字段。

```python
# FTP接触点.py 第 8/11 段：回环内置客户端的 FTP 帧辅助
class LoopbackFtpClient:
    """最小明文 FTP 客户端：只连隔离主机，按 PASV 被动模式收发文件。"""

    def __init__(self, host, port, user, password):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.reader = None
        self.writer = None

    async def connect(self):
        """建立控制通道并登录；连接失败退出 2（E_NET），口令拒绝退出 4（E_PERM）。"""
        try:
            self.reader, self.writer = await asyncio.open_connection(self.host, self.port)
        except OSError as exc:
            raise CardError(2, 'E_NET', 'E_NET: control connect failed: %s' % type(exc).__name__)
        await self._read_reply()
        await self._command('USER ' + self.user)
        reply = await self._command('PASS ' + self.password)
        if not reply.startswith('230'):
            raise CardError(4, 'E_PERM', 'E_PERM: FTP login denied')

    async def _command(self, line):
        """发一行控制命令并返回首行应答；不把口令回显到日志或 stdout。"""
        self.writer.write((line + '\r\n').encode('utf-8'))
        await self.writer.drain()
        return await self._read_reply()

    async def _read_reply(self):
        """读取一行控制应答，超时退出 2（E_TIMEOUT）。"""
        try:
            line = await asyncio.wait_for(self.reader.readline(), timeout=10)
        except asyncio.TimeoutError:
            raise CardError(2, 'E_TIMEOUT', 'E_TIMEOUT: control reply timed out')
        if not line:
            raise CardError(2, 'E_NET', 'E_NET: control channel closed')
        return line.decode('utf-8', errors='replace').strip()

    @staticmethod
    def _parse_pasv(reply, host):
        """从 227 应答解析 (h1,h2,h3,h4,p1,p2) 的被动端口；只允许隔离主机。"""
        match = re.search(r'\((\d+),(\d+),(\d+),(\d+),(\d+),(\d+)\)', reply)
        if not match:
            raise CardError(3, 'E_FRAME', 'E_FRAME: invalid PASV reply')
        pasv_port = int(match.group(5)) * 256 + int(match.group(6))
        if not 1 <= pasv_port <= 65535 or host not in ('127.0.0.1', '::1', 'localhost'):
            raise CardError(3, 'E_VERIFY', 'E_VERIFY: unsafe passive endpoint')
        return pasv_port

    async def _open_data(self):
        """发 PASV、解析 227 端口并连接被动数据通道，返回 (writer, reader)。"""
        reply = await self._command('PASV')
        pasv_port = self._parse_pasv(reply, self.host)
        try:
            reader, writer = await asyncio.open_connection(self.host, pasv_port)
        except OSError as exc:
            raise CardError(2, 'E_NET', 'E_NET: passive connect failed: %s' % type(exc).__name__)
        return writer, reader

    async def cwd(self, path):
        """切换虚拟目录；非 250 视为拒绝。"""
        reply = await self._command('CWD ' + path)
        if not reply.startswith('250'):
            raise CardError(3, 'E_VERIFY', 'E_VERIFY: CWD rejected')

    async def stor(self, virtual_path, payload):
        """以 PASV + STOR 上传字节并等待 226，复现 Alive/Payload/Results/外带文件。"""
        data_writer, _data_reader = await self._open_data()
        reply = await self._command('STOR ' + virtual_path)
        if not reply.startswith('150'):
            data_writer.close()
            raise CardError(3, 'E_FRAME', 'E_FRAME: STOR not started')
        data_writer.write(payload)
        await data_writer.drain()
        data_writer.close()
        final = await self._read_reply()
        if not final.startswith('226'):
            raise CardError(3, 'E_FRAME', 'E_FRAME: STOR not completed')

    async def retr(self, virtual_path):
        """以 PASV + RETR 下载字节并等待 226，用于读取 Response.txt 与载荷文件。"""
        _data_writer, data_reader = await self._open_data()
        reply = await self._command('RETR ' + virtual_path)
        if not reply.startswith('150'):
            raise CardError(3, 'E_FRAME', 'E_FRAME: RETR not started')
        data = await data_reader.read()
        final = await self._read_reply()
        if not final.startswith('226'):
            raise CardError(3, 'E_FRAME', 'E_FRAME: RETR not completed')
        return data

    async def quit(self):
        """发 QUIT 并关闭控制写通道。"""
        await self._command('QUIT')
        self.writer.close()
```
条件：见卡头前提；`_parse_pasv` 只允许 `127.0.0.1`/`::1`/`localhost` 的被动端点，避免误连其他主机；本客户端不执行任何系统命令。
检测/噪声：客户端本身只产生回环 TCP 连接与明文 FTP 命令；服务端侧 `ftp.cmd`/`ftp.stor`/`ftp.retr` 日志与抓包结果一一对应。

### 9. `--demo` 回环五步交互编排

本段按固定顺序上传 `Alive.txt`、下载 `Response.txt`、上传 `Payload.txt`、下载载荷文件、上传 `Results.txt` 与任意外带文件，逐条覆盖 `handle_agent_file` 的四条分支；`paw` 取固定测试值 `labpaw01`，所有 JSON 都是自造最小心跳，不含真实指令、结果与凭据。

```python
# FTP接触点.py 第 9/11 段：--demo 回环五步交互编排
async def run_demo_client(cfg):
    """在回环 FTP 上跑完 Alive/Response/Payload/Results/上传五类文件交互。"""
    paw = 'labpaw01'
    client = LoopbackFtpClient(cfg['ftp_host'], cfg['ftp_port'],
                               cfg['ftp_user'], cfg['ftp_pass'])
    await client.connect()
    try:
        # 虚拟根 / 对应 <ftp_server_dir>；登录后默认位于 /
        await client.cwd('/')
        # 步骤 1：Alive.txt 触发 contact_caldera_server 与 Response.txt 写入
        alive = json.dumps({'paw': paw, 'sleep_min': 30, 'sleep_max': 60,
                            'watchdog': 0, 'executors': ['sh', 'cmd']}).encode('utf-8')
        await client.stor('/Alive.txt', alive)
        # 步骤 2：RETR 读取 Response.txt，核对 paw/sleep/watchdog/instructions 字段
        response_raw = await client.retr('/' + paw + '/Response.txt')
        response = json.loads(response_raw.decode('utf-8'))
        for field in ('paw', 'sleep', 'watchdog', 'instructions'):
            if field not in response:
                raise CardError(3, 'E_FRAME', 'E_FRAME: Response.txt missing %s' % field)
        # 步骤 3：Payload.txt 触发 file_svc.get_file，写回 demo_payload.bin
        payload_req = json.dumps({'paw': paw, 'file': 'demo_payload.bin'}).encode('utf-8')
        await client.stor('/Payload.txt', payload_req)
        payload_body = await client.retr('/' + paw + '/demo_payload.bin')
        if not payload_body.startswith(b'CSKF-LAB-DEMO-PAYLOAD:'):
            raise CardError(3, 'E_VERIFY', 'E_VERIFY: unexpected demo payload')
        # 步骤 4：Results.txt 只提交心跳，不生成新的 Response.txt
        results = json.dumps({'paw': paw, 'results': [
            {'id': 'lab-link-01', 'output': 'lab demo output', 'status': 0, 'pid': 0}
        ]}).encode('utf-8')
        await client.stor('/Results.txt', results)
        # 步骤 5：任意文件名走 submit_uploaded_file，落到 files/<paw>/
        await client.stor('/' + paw + '/demo_upload.txt', b'cskf-lab-exfil-demo')
        await client.quit()
        print('demo ok: Alive/Response/Payload/Results/exfil verified on loopback')
    except BaseException:
        # 任一分支失败都先关闭控制通道，再向上抛给 main 统一映射退出码
        try:
            client.writer.close()
        except AttributeError:
            pass
        raise
```
条件：见卡头前提；`--demo` 只与本地自建监听通信，`paw` 与结果为虚构测试值，不执行任何 ability；`Response.txt` 缺字段退出 3（`E_FRAME`）。
检测/噪声：一次 `--demo` 产生 5 次 `STOR` 与 2 次 `RETR`、7 组 `PASV`/`227` 被动端口；落盘可见 `<FTP_ROOT_DIR>/<paw>/Response.txt`、`<paw>/demo_payload.bin` 与 `files/<paw>/demo_upload.txt`。

### 10. 离线只读 `--selftest`

`run_selftest` 只做配置合并结果核对、文件名正则分支核对、JSON 解码拒绝用例与 `create_beacon_response` 字段核对；不实例化 `FtpHandler`、不创建 `<FTP_ROOT_DIR>`、不打开任何套接字。`create_beacon_response` 以未绑定方式调用且 `pending_contact == contact`，因此不会触发日志分支或依赖服务实例。

```python
# FTP接触点.py 第 10/11 段：离线只读 --selftest
async def run_selftest(cfg):
    """只读核对配置、文件名分支与心跳响应字段；不监听、不联网、不落盘。"""
    if cfg['ftp_host'] not in ('127.0.0.1', '::1', 'localhost'):
        raise CardError(1, 'E_ARG', 'E_ARG: selftest expects loopback host')
    if not 1 <= cfg['ftp_port'] <= 65535:
        raise CardError(1, 'E_ARG', 'E_ARG: selftest port out of range')
    # 按上游 handle_agent_file 的正则核对四条分支的归类
    expected = [('Alive.txt', 'alive'), ('Payload.txt', 'payload'),
                ('Results.txt', 'results'), ('demo_upload.txt', 'other')]
    for filename, branch in expected:
        matched = ('alive' if re.match(r'^Alive\.txt$', filename) else
                   'payload' if re.match(r'^Payload\.txt$', filename) else
                   'results' if re.match(r'^Results\.txt$', filename) else 'other')
        if matched != branch:
            raise CardError(3, 'E_VERIFY', 'E_VERIFY: route mismatch for %s' % filename)
    # 非法 JSON 与越界 paw 必须在进入心跳前被拒绝
    for bad in (b'\xef\xbb\xbf{}', b'[]', b'not-json'):
        try:
            FtpHandler._decode_agent_json(bad)
        except CardError:
            continue
        raise CardError(3, 'E_VERIFY', 'E_VERIFY: agent JSON reject failed')
    for bad_paw in ('../escape', '', 'a/b'):
        try:
            safe_paw(bad_paw)
        except CardError:
            continue
        raise CardError(3, 'E_VERIFY', 'E_VERIFY: paw sanitize failed')
    # 以未绑定方式调用 create_beacon_response，避免构造 FtpHandler 创建目录
    agent = LabAgent('labpaw01')
    _paw, response = await FtpHandler.create_beacon_response(None, agent, [])
    for field in ('paw', 'sleep', 'watchdog', 'instructions'):
        if field not in response:
            raise CardError(3, 'E_FRAME', 'E_FRAME: beacon missing %s' % field)
    if 'new_contact' in response:
        raise CardError(3, 'E_VERIFY', 'E_VERIFY: unexpected new_contact')
    emit_log('INFO', 'selftest.ok', 'config and routing self-check passed')
    print('selftest ok: routes=4 beacon_fields=4 no_listen=1 no_write=1')
```
条件：见卡头前提；`--selftest` 要求 `<FTP_HOST>` 为回环地址且 `<FTP_PASS>` 已注入，只读运行。
检测/噪声：无独立网络或文件行为；仅向 `stderr` 写一条 `selftest.ok`、向 `stdout` 写一行摘要。

### 11. `run` 编排与 `main` 异常兜底

`run` 按 D02 第 3.2 节顺序完成参数解析、配置合并、`check_config` 语义回填与校验，写一条不含口令的 `config.loaded`，再按 `--selftest`/`--demo`/常驻监听三种模式分流。`main` 把 `CardError`、`OSError`、`KeyboardInterrupt` 与未预期异常统一映射为 D02 退出码 0–4，并在退出前由 `FtpHandler.stop` 关闭监听。

```python
# FTP接触点.py 第 11/11 段：run 编排与 main 异常兜底
async def run(argv):
    """按 D02 加载配置并分流 selftest/demo/常驻监听；返回退出码 0。"""
    try:
        args = parse_args(argv)
    except SystemExit:
        # argparse 的未知参数或缺值统一转为退出 1（E_ARG）
        raise CardError(1, 'E_ARG', 'E_ARG: invalid command line')
    set_log_level(args.log_level or DEFAULTS['log_level'])
    cfg = validate_config(check_config(merge_config(args, os.environ)))
    set_log_level(cfg['log_level'])
    emit_log('INFO', 'config.loaded',
             'config loaded: ftp_host=%s ftp_port=%d ftp_root_dir=%s log_level=%s' %
             (cfg['ftp_host'], cfg['ftp_port'],
              os.path.basename(cfg['ftp_root_dir']), cfg['log_level']))
    if args.selftest:
        await run_selftest(cfg)
        return 0
    contact_svc = LabContactSvc()
    file_svc = LabFileSvc(cfg['ftp_root_dir'])
    handler = FtpHandler(contact_svc, file_svc, cfg['ftp_host'], cfg['ftp_port'],
                         cfg['ftp_user'], cfg['ftp_pass'],
                         os.path.basename(cfg['ftp_root_dir']))
    await handler.start()
    try:
        if args.demo:
            await run_demo_client(cfg)
            return 0
        # 常驻模式等待 Ctrl+C；不启动真实 agent，也不主动外连
        await asyncio.Event().wait()
    finally:
        await handler.stop()


def main(argv=None):
    """程序入口：把受控错误、系统错误与未知异常映射为 D02 退出码 0–4。"""
    try:
        return asyncio.run(run(sys.argv[1:] if argv is None else argv))
    except CardError as exc:
        emit_log('ERROR', 'fatal', 'aborted', rc=exc.code,
                 err='%s: %s' % (exc.short_code, exc.detail))
        return exc.code
    except KeyboardInterrupt:
        emit_log('INFO', 'ftp.server.stopped', 'interrupted by operator')
        return 0
    except PermissionError:
        emit_log('ERROR', 'fatal', 'aborted', rc=4, err='E_PERM: filesystem denied')
        return 4
    except OSError:
        emit_log('ERROR', 'fatal', 'aborted', rc=2, err='E_NET: socket or file error')
        return 2
    except Exception as exc:
        emit_log('ERROR', 'fatal', 'aborted', rc=2,
                 err='E_INTERNAL: %s' % type(exc).__name__)
        return 2


if __name__ == '__main__':
    sys.exit(main())
```
条件：见卡头前提；`--selftest` 与 `--demo` 均要求 `<FTP_PASS>` 注入；常驻模式仅在隔离靶场手动停止，不自动重启监听。
检测/噪声：`config.loaded` 与 `fatal` 只记阶段、主机、端口与短码，不打印 `<FTP_PASS>`、载荷或 `paw` 原值；常驻模式监听 `ftp.server.started` 中的本地地址与端口。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印选项用法，不读配置、不监听 | 0 | `E_OK` |
| `--selftest` | 核对四层配置、四分支文件名路由正则、非法 JSON/paw 拒绝与 `Response.txt` 四字段；输出 `selftest ok: routes=4 beacon_fields=4 no_listen=1 no_write=1`；不建目录、不监听 | 0 | `E_OK`（`selftest.ok`） |
| `--demo` | 回环自建 FTP，完成 5 次 `STOR`、2 次 `RETR` 与 `files/<paw>/` 写入后主动停止监听，输出 `demo ok: ...` | 0 | `E_OK`（`ftp.stor`、`ftp.beacon.response`、`ftp.exfil.saved`、`ftp.server.stopped`） |
| 常驻模式（无 `--demo`/`--selftest`） | 在 `<FTP_HOST>:<FTP_PORT>` 等待连接，接受 `STOR` 并按文件名分支处理；`Ctrl+C` 关闭监听 | 0 | `E_OK`（`ftp.server.started` → `ftp.server.stopped`） |
| `<FTP_PASS>` 缺失或为空 | `check_config` 不回填默认口令，进入 `E_ARG` | 1 | `E_ARG`（`fatal`） |
| `<FTP_HOST>` 非回环/隔离私网、`<FTP_PORT>` 越界、`<FTP_USER>` 非法、`<FTP_ROOT_DIR>` 含 `..`、`--log-level` 非枚举、未知参数 | 参数校验前拒绝，不监听、不写文件 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config` 不存在或不可读 | 不继续合并 | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、顶层非对象、超 1 MiB；`ftp_port` 非整数 | 文件层或类型层拒绝 | 3 | `E_JSON` / `E_VERIFY` |
| 绑定 `<FTP_HOST>:<FTP_PORT>` 失败、被动数据连接失败或控制通道断开 | 记 `E_NET` 并停止；非 demo 模式由 `main` 兜底 | 2 | `E_NET`（`fatal` 或 `ftp.stor`） |
| `PASV` 后 10 秒无数据连接 | 回 FTP `425 Can not open data connection`；传输中读超时回 `426` | 2 或 3 | `E_TIMEOUT` / `E_FRAME` |
| `USER`/`PASS` 不匹配；`<FTP_ROOT_DIR>` 或外带目录写入被拒；口令登录失败 | FTP 回 `530` 并记 WARN；本地写拒绝退出 4 | 4 | `E_PERM` |
| `STOR` 父目录不存在或虚拟路径含 `..` | FTP 回 `550 path unreachable` 或 `E_VERIFY`，不进入数据通道 | 3 | `E_VERIFY` / `E_FRAME` |
| `Alive.txt`/`Payload.txt`/`Results.txt` 非 JSON 对象或 `paw` 清洗后为空 | 拒绝心跳，不写 `Response.txt` | 3 | `E_JSON` / `E_FRAME` |
| `write_file` 发生 `IOError` 或 `paw` 越界 | 只记 `ftp.file.error`，按上游语义不中断 FTP 会话 | 4（仅日志 `rc`） | `E_PERM`（`ftp.file.error`） |

上游 `contact_ftp.py` 自身没有退出码或 JSON Lines 日志：解析失败、心跳异常等走 Python `logging` 与 asyncio 任务异常，FTP 侧只体现为 `550`/`425`/`426` 或无 `226`；上表的退出码与短码属于**卡内复现程序**按 D02 第 5 节新增的口径，不归因于上游代码。

## 对应检测观测

以下观测点来自库内 [contact_ftp.py](../../Caldera/app/contacts/contact_ftp.py) 的静态阅读、[default.yml](../../Caldera/conf/default.yml) 第 8–12、31 行与 RFC 959 明文 FTP 语义；本卡未抓包、未采集实机事件，规则名与阈值**写卡时回填**。

- **传输与端口**：控制通道为明文 TCP，上游默认 `0.0.0.0:2222`（`default.yml` 第 8–9 行），本卡示例只用回环 `<FTP_HOST>:<FTP_PORT>`。无 FTPS/TLS，账号与口令以 `USER`/`PASS` 明文传输；数据通道由 `PASV` → `227 Entering Passive Mode (h1,h2,h3,h4,p1,p2)` 协商临时高位端口，再建独立 TCP 连接承载 `STOR`/`RETR`。抓包或 Zeek `ftp.log` 关注 `command=USER|PASS|PASV|STOR|RETR`、`reply_code=220|230|227|150|226|425|426|550`、被动端口与同一控制连接的关联；`conn.log` 可见控制连接长期保活、大量短生命周期被动数据连接，关联方法见 [从 FTP 控制记录追到数据连接](../../../Zeek日志/ZeekFTP控制与数据关联/说明.md) 与 [Zeek 连接方向与计数](../../../Zeek日志/Zeek连接方向与计数/说明.md)（字段以部署版本为准）。Suricata `ftp` 解析器字段（`ftp.command`、`ftp.reply`、`ftp.command_data`）与 `eve.json` 可做规则方向，语法见 [Suricata 规则语法与测试导读](../../../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md)。
- **固定文件名与目录形态**：上行 `STOR` 文件名固定为 `Alive.txt`（JSON 心跳）、`Payload.txt`（JSON 载荷请求，含 `paw`/`file`）、`Results.txt`（JSON 结果与心跳）；下行 `RETR` 固定取 `<paw>/Response.txt`（`paw`/`sleep`/`watchdog`/`instructions` 与可选 `new_contact`）和载荷请求指定的文件；外带文件以 `<paw>/<任意文件名>` 形态上传后落入 `files/<paw>/`（上游 `exfil_dir` 默认 `/tmp/caldera`）。`Response.txt` 的 `instructions` 是两层 JSON 编码字符串，`paw` 由 `contact_svc._sanitize_paw` 保留 `\w`、`.`、`-`（[contact_svc.py](../../Caldera/app/service/contact_svc.py) 第 106–112 行）。注意 `ftp_dir/<paw>/` 与 `files/<paw>/` 是两条不同落盘路径，前者由 `write_file` 写，后者由 `submit_uploaded_file` 写。
- **账号与时限线索**：`setup_ftp_users` 无条件创建匿名只读账号 `/anon`（第 73–84 行），主账号最大 256 连接、匿名 5 连接，单连接读写限速 100 KiB/s（第 9–12、67–84 行）；这些是配置侧事实，不等同于活跃告警。`STOR` 的 `550 path unreachable`、数据通道 `425`/`426` 与缺失 `226` 可作为失败分支判读依据。
- **主机侧**：服务端进程在 `<cwd>/<user_dir>/<paw>/` 与外带目录留下文件；Windows 可用 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`）与 Sysmon 11（`FileCreate`：`TargetFilename`）关联落盘，Linux 可用 auditd `execve`/`openat` 或 inotify 监控上述目录；采集前提见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Sigma 规则说明](../../../../检测响应/Sigma规则/README.md)。仅凭 FTP 端口或文件名不能定性，应与回环/隔离网段范围、被动端口节律和进程归属联合判断。
- **ATT&CK 与库内检测资料**：回填 `T1071.002` Application Layer Protocol: File Transfer Protocols（Command and Control，<https://attack.mitre.org/techniques/T1071/002/>，2026-12-22 核对官方页面）；若使用非标准控制端口可另记 `T1571`，本卡不固定非标准端口。库内检测映射见 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 第 58 行（同一管理网多协议回连入口的治理读法），Caldera FTP 专用 Sigma/YARA 规则与阈值**写卡时回填**，命中与误报未实测。

## 清理与回滚

本卡只做静态阅读与不联网、不落盘的 `--selftest`，未改动系统；以下步骤供在隔离虚拟机或一次性临时目录实际启动服务/执行 `--demo` 后恢复环境，写卡时未执行 Caldera FTP 部署或靶场实测。

- **准备与快照**：部署前给隔离虚拟机打快照，仅使用回环或隔离网段；在一次性目录（例如 `$HOME/caldera-lab`）克隆或解压源码并建 venv，不复用宿主机真实配置与凭据。
- **停止监听与会话**：`--demo` 模式自行停止；常驻模式在运行终端按 `Ctrl+C`，由 `FtpHandler.stop()` 关闭监听与活动会话。复验 `ss -lntup | grep -E ':(<FTP_PORT>|2222)\b'`（Windows 用 `netstat -ano | findstr :<FTP_PORT>`）无本卡监听；只结束自己启动的 PID，不做宽泛 `pkill -f`。
- **删除测试产物**：删除一次性目录内的 `<FTP_ROOT_DIR>`（含 `<paw>/Response.txt`、`<paw>/demo_payload.bin`、`files/<paw>/demo_upload.txt`）、`caldera-lab` 临时目录、`conf/local.yml`（或恢复部署前备份）、`exfil_dir` 与日志/抓包副本；恢复快照可一次覆盖上述改动并复验。
- **凭据与配置清理**：删除仅存于未入库临时配置的 `<FTP_PASS>` 与自建 `users` 条目；清除当前 shell 的 `CSKF_FTP_HOST`、`CSKF_FTP_PORT`、`CSKF_FTP_USER`、`CSKF_FTP_PASS`、`CSKF_FTP_ROOT_DIR`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL`（Bash `unset ...`，PowerShell `Remove-Item Env:CSKF_*`），在新会话确认不再存在。
- **复验**：`python3 FTP接触点.py --selftest` 退出 0 且输出 `no_listen=1 no_write=1`；上述端口无监听；一次性目录、FTP 根目录、外带目录与临时配置已删除；若为采集临时启用抓包或目录监控，停掉采集会话并删除 `.pcap`/`.evtx` 副本，确认系统状态与测试前一致。

## 来源与许可

### 库内文件与上游原文

- 上游原文（Apache Caldera / 原 MITRE Caldera）：[contact_ftp.py](../../Caldera/app/contacts/contact_ftp.py)（222 行，本卡逐行核对）、[contact_svc.py](../../Caldera/app/service/contact_svc.py)（第 57–93、106–112 行）、[default.yml](../../Caldera/conf/default.yml)（第 8–12、31 行）、[requirements.txt](../../Caldera/requirements.txt)（第 22 行 `aioftp==0.27.2`）、[README.md](../../Caldera/README.md)（第 57–64、199–201 行）、[LICENSE](../../Caldera/LICENSE)、[NOTICE](../../Caldera/NOTICE)。
- 上游版本：仓库 `https://github.com/apache/caldera`（原 `https://github.com/mitre/caldera`），固定提交 `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b`，本库取得日期 2026-12-20；来源与许可依据见 [来源说明：控制通道与远程任务](../../../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)，逐文件哈希见 [校验清单.sha256](../../校验清单.sha256)。许可为 Apache License 2.0（`LICENSE`、`NOTICE`）。`app/utility/base_world.py`、`app/service/file_svc.py` 与 `aioftp` 源码未在库内归档，卡内只到调用签名与配置默认值，不推断其内部实现。
- 库内导读与约定：[HTTP接触点服务.md](HTTP接触点服务.md)（同提交 HTTP/DNS 接触点对照）、[部署与contact对照.md](部署与contact对照.md)（第 138–140、253 行 FTP 配置与匿名账号提示）、[Caldera能力链与adversary配置注释.md](../../Caldera能力链与adversary配置注释.md)（第 24–28 行）、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)（第 58 行）、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道与远程任务代码卡 README](../README.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02）、[数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-84）。

### 官方文档、标准与外部组件核对（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Apache Caldera 官方仓库与文档 | <https://github.com/apache/caldera> ；<https://caldera.readthedocs.io/en/latest/How-to-Build-Agents.html> | 接触点配置、心跳 profile 与 sleep/watchdog/instructions 语义；本卡以库内固定提交源码为准 |
| aioftp（上游依赖） | <https://github.com/pohmelie/aioftp> | `aioftp.User`/`Permission`/`ConnectionConditions`/`PathPermissions`/`Server` 的用途；本卡未安装该包 |
| RFC 959 | <https://www.rfc-editor.org/rfc/rfc959> | FTP 控制命令 `USER`/`PASS`/`PASV`/`STOR`/`RETR`、应答码 `150`/`226`/`227`/`425`/`426`/`550` 与被动模式数据通道 |
| MITRE ATT&CK T1071.002 | <https://attack.mitre.org/techniques/T1071/002/> | Application Layer Protocol: File Transfer Protocols，Command and Control |
| Python 官方文档 | <https://docs.python.org/3/library/asyncio.html> | `asyncio.start_server`、`StreamReader`/`StreamWriter` 与 `Server.accept()` 语义 |

### 许可

本文与所附 `FTP接触点.py` 为项目原创内容，采用 MIT 许可（项目补写）。上游 Caldera 源码摘录版权归 The Apache Software Foundation，按 Apache License 2.0 在卡内引用并保留提交、`LICENSE` 与 `NOTICE` 链接；本卡只在对照说明中补写中文注释，未修改库内上游原文，未复制 `aioftp` 代码。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意载荷；`127.0.0.1`、`2222`、`labpaw01`、`cskf_ftp_user` 与示例时间戳均为隔离靶场或虚构值。

取得日期：2026-12-22。
