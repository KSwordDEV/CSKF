# Sliver TCP stager 分阶段载荷投递（R-C2X-77）
语言/运行时：Go 1.21+（单文件标准库实验程序，不导入 Sliver 内部包；对照 Sliver 服务端为 Go，固定提交 `42770b9` 的 `go.mod` 声明 `go 1.27.3`） ｜ 平台与架构：服务端 Linux/Windows x64（Sliver 服务端跨平台；本卡程序只绑定本机回环） ｜ 依赖与版本：Go 1.21+ 标准库（`net`、`crypto/sha256`、`encoding/json` 等）；对照源码为 `github.com/bishopfox/sliver` 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（GPL-3.0，库内 2026-12-20 取得） ｜ 前提与权限：仅本地隔离靶场，`<STAGER_HOST>` 仅回环地址；stage2 用本机生成的测试字节，不投递真实主机、不执行载荷；绑定 1024 以下端口需管理员/root，默认用高位端口 1234 ｜ 动作：`StartTCPStagerListenerJob(host, port, name, shellcode)` → `StartTCPListener(bindIface, port, data)`（`net.Listen("tcp", ...)` 后 `go acceptConnections`）→ `acceptConnections` 循环 `ln.Accept`（`*net.OpError` 且 `Op == "accept"` 时退出，其余记错误继续）→ `handleConnection` 记日志后 `conn.Write(data)` 一次性写出 stage2 并 `conn.Close()`；`--prepend-size` 按 `prependPayloadSize` 加 4 字节小端长度前缀，客户端按 `Stagers.md` meterpreter 协议先读长度再下载 stage2；`JobCtrl` 信号 → `ln.Close()` → 退出 accept 并移除 Job ｜ 占位符：`<STAGER_HOST>`、`<STAGER_PORT>`、`<STAGER_NAME>`、`<STAGER_SHELLCODE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-77 的完整可构建 Go 1.21+ 单文件实验程序，源文件保存为 `TCP分阶段载荷投递.go`（UTF-8 无 BOM）。用途是在本机回环隔离靶场复现 Sliver TCP stager 监听器的分阶段载荷投递：`StartTCPStagerListenerJob` 建 Job、`StartTCPListener` 用 `net.Listen("tcp", ...)` 绑定并后台起 `acceptConnections`，每个入站连接由 `handleConnection` 记日志后一次性 `conn.Write(data)` 写出 stage2 测试字节并 `conn.Close()`；同时对照 `Stagers.md` 的 meterpreter 分阶段协议（对端先读 4 字节长度再下载 stage2）、`--prepend-size` 的长度前缀、监听器 Job 通过 `JobCtrl` → `ln.Close()` 的关闭路径，以及单边短连接、写出后立即 FIN 的检测观测。

- 只使用回环 `<STAGER_HOST>`（默认 `127.0.0.1`，仅接受 `127.0.0.1`/`::1`/`localhost`）、测试端口 `<STAGER_PORT>`（默认 `1234`）、作业名 `<STAGER_NAME>` 和本机测试 stage2 文件 `<STAGER_SHELLCODE_FILE>`；不写真实域名、公网 IP、密钥、令牌与外部服务地址。程序在配置校验阶段强制拒绝非回环主机。
- 测试 stage2 由本程序 `--mode gen` 在本机生成：固定标记 `CSKF-LAB-STAGE2-TEST-ONLY` 加 xorshift 确定性填充，是**非可执行测试字节**，不投递到真实主机、不加载、不执行；`--mode server` 只原样发送该文件（可选加 4 字节长度前缀），`--mode client` 只把收到的字节留在内存并计算长度与 SHA-256 前缀，不写盘、不执行。
- 实验程序按库内固定提交的 `server/c2/tcp-stager.go` 与 `server/c2/jobs.go` 手工复刻监听与 Job 行为，不导入 Sliver 内部包，也不启动真实 `sliver-server`/`sliver-client`：上游服务端 `go.mod` 要求 `go 1.27.3`，且 `server/rpc/rpc-jobs.go` 未随库内快照归档，真实 `stage-listener` 命令到 RPC 请求的字段拼装无法离线确认。本卡程序只依赖 Go 标准库，可与本卡客户端互通，用于协议与检测教学；真实 Sliver 的 stage2（如 shellcode、压缩或加密后的字节）未归档、未生成，其与 Metasploit `custom` stager 的实际互通性未在本卡验证。
- 程序无任务循环、无会话状态、无握手、无 TLS/HTTP/编码器、不从对端读取任何字节：每条连接收到同一份 `data`，写完后立即关闭；失败分支（绑定失败、写出错误、客户端连接失败、长度非法、截断、额外字节、停止超时）写明退出码与短码。日志、占位符、配置优先级与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）执行；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。
- 上游事实以库内固定提交为准：[server/c2/tcp-stager.go](../../Sliver/server/c2/tcp-stager.go)（65 行）、[server/c2/jobs.go](../../Sliver/server/c2/jobs.go)（`StartTCPStagerListenerJob` 第 231–264 行）、官方文档 [Stagers.md](../../Sliver/docs/sliver-docs/pages/docs/md/Stagers.md)、RPC 入口 [rpc-stager.go](../../Sliver源码架构/上游原文/sliver/server/rpc/rpc-stager.go)（`StartTCPStagerListener` 第 32–53 行）与生成侧 [rpc-generate.go](../../Sliver源码架构/上游原文/sliver/server/rpc/rpc-generate.go)（`GenerateStage` 第 1159–1163 行、`prependPayloadSize` 第 1259–1264 行）；观测口径参考 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **监听入口与返回**。`StartTCPStagerListenerJob(host, port, name, shellcode)`（`jobs.go:232-236`）先调用 `StartTCPListener(host, port, shellcode)`；`StartTCPListener(bindIface, port, data)`（`tcp-stager.go:33-42`）记 `Starting Raw TCP listener on %s:%d` 后 `net.Listen("tcp", fmt.Sprintf("%s:%d", bindIface, port))`，绑定失败调用 `mtlsLog.Error(err)` 并返回 `nil, err`，成功则 `go acceptConnections(ln, data)` 并返回 `ln`。注意绑定失败时**不创建 Job**（上游注释 `If we fail to bind don't setup the Job`），也不登记 `core.Jobs`；`name` 只写入 `ProfileName`，不参与监听地址。绑定失败日志用了 `mtlsLog` 而不是 `tcpLog`，属上游源码现状，排查日志分类时以消息文本为准。
2. **`acceptConnections` 的退出与继续条件**。`tcp-stager.go:44-56` 无限循环 `ln.Accept()`：若 `err` 是 `*net.OpError` 且 `errType.Op == "accept"` 则 `break` 退出（`ln.Close()` 后典型错误为 `use of closed network connection`）；其他任何错误记 `tcpLog.Errorf("Accept failed: %v", err)` 后 `continue`，不退出循环。若错误持续出现（如监听 fd 异常但未关闭），循环会高频打日志，需要外部停止 Job。每个成功连接都 `go handleConnection(conn, data)`，不限制并发连接数，也没有连接队列或超时配置。
3. **`handleConnection` 只做一次写出并立即关闭**。`tcp-stager.go:58-65`：先 `mtlsLog.Infof("Accepted incoming connection: %s", conn.RemoteAddr())`，再 `tcpLog.Infof("Sending shellcode (%d)\n", len(data))`，然后 `conn.Write(data)` 与 `conn.Close()`。**`Write` 的返回值与错误均未检查**；不调用 `SetDeadline`，不读取对端请求，不保留连接对象、会话 ID、任务队列或心跳；同一 `data` 对每个连接重复发送。若对端不读且数据大于发送缓冲，`Write` 可能阻塞在连接 goroutine 内，而 `ln.Close()` 不会关闭既有连接，Job 停止后该 goroutine 仍可能继续阻塞到进程退出。
4. **本传输没有会话与任务循环**。`data` 是预先构建好的 stage2 字节（shellcode 或其他格式），`tcp-stager.go` 不解析协议、不查掩码、不做编码/加密、不写 `sliver.db` 任务行，也不触发 `audit.json` 的新会话/新 beacon 记录；只有 stage2 被执行并主动连接 C2（例如 mTLS/HTTP）后，团队服务器才会看到会话。检测时把 stager 监听连接与后续 C2 会话按时间、对端 IP 与后续会话 `ActiveC2` 关联，不要把 stager 连接本身当成 Sliver 会话。
5. **Job 字段与关闭路径**。`StartTCPStagerListenerJob` 在 `StartTCPListener` 成功后构造 `core.Job{ID: core.NextJobID(), Name: "TCP", Description: "Raw TCP listener (stager only)", Protocol: "tcp", Port: port, JobCtrl: make(chan bool), ProfileName: name}`（`jobs.go:238-246`），随后起 goroutine 阻塞在 `<-job.JobCtrl`，再 `core.Jobs.Add(job)` 并返回。停止时向 `JobCtrl` 发送信号（无缓冲通道）：goroutine 记 `Stopping TCP listener (%d) ...`，调用 `ln.Close()`，执行 `core.Jobs.Remove(job)`，再发布 `consts.JobStoppedEvent`（`jobs.go:248-259`）。源码注释写 `Kills listener GoRoutines ... but NOT connections`（原注释从 mTLS 监听复制而来）：`ln.Close()` 只让 `accept` 循环退出，已接受连接由各自 `handleConnection` 写完并自行关闭。
6. **RPC 入口与 `0.0.0.0` 回退**。操作员 RPC `StartTCPStagerListener`（`rpc-stager.go:32-53`）先 `checkInterface(req.GetHost())` 检查主机地址是否绑定在本机网卡；不匹配或接口枚举/解析失败时把 `host` 改为 `"0.0.0.0"`，再调用 `c2.StartTCPStagerListenerJob(host, uint16(req.GetPort()), req.ProfileName, req.GetData())`；成功后写入 `clientpb.ListenerJob{JobID, Type: constants.StageListenerStr, TCPConf: req}` 到数据库并返回 `StagerListener{JobID}`，失败返回 `rpcError(err)`。本卡实验程序只允许回环地址，**不实现 `0.0.0.0` 回退**；如果配置了非回环主机，配置阶段直接退出 1（`E_ARG`）。
7. **meterpreter 分阶段协议与 `--prepend-size`**。`Stagers.md` 第 5–14 行描述的协议为：对端先读 stage 2 大小（TCP stager 为线上前 4 字节），再下载 stage 2，按读到的长度分配内存并写入 stage；因此使用 Metasploit `custom` stager 时必须给 `stage-listener` 加 `--prepend-size`（第 88–116 行）。`prependPayloadSize`（`rpc-generate.go:1259-1264`）把 `uint32(len(payload))` 以**小端**写入 4 字节前置；`GenerateStage` 中顺序为：`req.PrependSize` 时先 `prependPayloadSize(fileData)`，随后才处理 `Compress`（zlib/gzip/deflate）与 `AES`/`RC4` 加密（`rpc-generate.go:1159-1183`）。因此同时启用压缩/加密时，长度前缀会先被拼入再随整体压缩/加密，对端看到的不是明文 4 字节长度；本卡程序只复刻“原样”与“前置 4 字节小端长度”两种形态，不实现压缩与加密。`stage-listener` 只接受 `tcp://`、`http://`、`https://` 的 `scheme://IP:PORT`；`generate stager` 命令已移除；`custom/reverse_http` 与 Sliver shellcode 不兼容（stager 崩溃），文档建议改用 `custom/reverse_winhttp`。
8. **上游职责边界与未归档项**。`StartTCPStagerListenerJob` 只接收 `shellcode []byte` 并原样写出；`--prepend-size` 由哪一层把 `GenerateStage`/`prependPayloadSize` 的结果装入 `StagerListenerReq.Data`（库内 `server/rpc/rpc-jobs.go` 与监听命令 CLI flag 未归档）**待核实**；本卡以 `rpc-generate.go` 与 `Stagers.md` 对照实现一个等价的前置选项。`StopJob` 的具体 RPC 也未归档，本卡按 `JobCtrl <- true` 的消费端语义模拟。Stage 2 的真实 shellcode 生成（Windows Donut、Linux/macOS 压缩选项）不在本卡范围，实验只用本机生成的确定性测试字节。
9. **本卡实验程序的替身与失败开关**。`--mode server` 读取 `<STAGER_SHELLCODE_FILE>`，按 `--prepend-size` 决定是否加前缀后调用 `startTCPStagerListenerJob`，等待 SIGINT/SIGTERM 后向 `JobCtrl` 发信号并等待清理与 accept 退出；`--mode client` 默认按 meterpreter 协议先 `io.ReadFull` 4 字节小端长度校验 `1..16 MiB` 再读满 stage2，`--raw` 则读到 EOF；收到后只记长度与 SHA-256 前 8 位并尝试再读 1 字节核对立即 FIN（读到额外字节记 `E_FRAME`，读到 EOF 记 `client.fin_observed`）。`--mode gen` 写测试载荷，`--mode selftest` 只读验证前缀布局、长度解析、错误分类与配置校验，不监听、不联网、不写文件。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的六项；`<STAGER_HOST>`、`<STAGER_PORT>`、`<STAGER_NAME>`、`<STAGER_SHELLCODE_FILE>` 对应本卡清单行的专用写法（类型分别按 D02 的 host/uint16/string/path 规则），`<CONFIG_FILE>` 与 `<LOG_LEVEL>` 为 D02 通用配置/日志项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期默认（Go 变量） | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<STAGER_HOST>` | host，默认 `127.0.0.1`；靶场用回环或私网，本实验只允许 `127.0.0.1`/`::1`/`localhost` | `stager_host` | `CSKF_STAGER_HOST` | `defaultStagerHost`（`-X main.defaultStagerHost`） | 监听绑定地址与客户端连接地址 |
| `<STAGER_PORT>` | uint16，默认 `1234`，范围 1–65535 | `stager_port` | `CSKF_STAGER_PORT` | `defaultStagerPort` | 监听与连接端口；对应 `Stagers.md` 与部署说明的 `tcp://127.0.0.1:1234` 示例 |
| `<STAGER_NAME>` | string，默认 `cskf-lab-tcp-stager`，1–64 字符 `[A-Za-z0-9._-]` | `stager_name` | `CSKF_STAGER_NAME` | `defaultStagerName` | 传给 `startTCPStagerListenerJob` 的 `name`，写入 `job.ProfileName` |
| `<STAGER_SHELLCODE_FILE>` | path，默认 `./payload/stage2-test.bin`，1 B–16 MiB，路径 1–260 字符且不含 `..` | `stager_shellcode_file` | `CSKF_STAGER_SHELLCODE_FILE` | `defaultStagerShellcodeFile` | 本机测试 stage2 字节文件（`gen` 写、`server` 读）；不提交二进制 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `defaultConfigPath` | 可选 JSON 配置，≤1 MiB、UTF-8 无 BOM、顶层对象、禁止重复键与尾随内容 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `defaultLogLevel` | JSON Lines 日志过滤阈值 |

本卡自有程序选项（命令行专有，不扩展 D02 占位符）：`--mode server|client|gen|selftest`（默认 `server`）、`--prepend-size`（仅 `server`，等价 `stage-listener --prepend-size`）、`--raw`（仅 `client`，不读长度前缀）、`--gen-size <bytes>`（仅 `gen`，256–1048576，默认 4096）、`--selftest`（等价 `--mode selftest`）、`--help`。合并顺序为 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值`；`--prepend-size` 用于非 `server` 模式、`--raw` 用于非 `client` 模式、`--gen-size` 用于非 `gen` 模式均归 `E_ARG`（退出 1）；环境变量/JSON 数值解析失败或类型不符归 `E_VERIFY`（退出 3），越界归 `E_ARG`（退出 1）。

隔离靶场 `cskf.json` 示例（合法 JSON，复制后用 `jq -e .` 校验）：

```json
{
  "stager_host": "127.0.0.1",
  "stager_port": 1234,
  "stager_name": "cskf-lab-tcp-stager",
  "stager_shellcode_file": "./payload/stage2-test.bin",
  "log_level": "INFO",
  "mode": "server"
}
```
条件：仅在已授权隔离靶场临时目录使用；主机只写回环，不写真实地址、令牌、密钥与二进制；实验结束按「清理与回滚」删除配置与测试载荷，不提交入库。
检测/噪声：读取配置与父目录属于本地文件操作；`config.loaded` 只记主机、端口、名称、文件路径、模式、前缀开关与日志级别，不打印配置全文或载荷字节。

日志按 D02 第 4 节写 `stderr` 的 JSON Lines（UTF-8 无 BOM，每行 ≤4 KiB，不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `sliver-tcp-stager-lab`）、`event`、`session_id`（本传输无会话，恒空串）、`task_id`（本传输无任务，恒空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选字段 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`fatal`、`selftest.begin`、`selftest.failed`、`selftest.ok`、`payload.generated`、`payload.loaded`、`stage.prepared`、`listener.start`、`listener.stop`、`listener.accept`、`listener.accept_failed`、`listener.accept_panic`、`stage.write_begin`、`stage.write`、`stage.write_failed`、`conn.close`、`job.added`、`job.stop`、`job.removed`、`server.ready`、`server.stop_requested`、`server.stop`、`client.begin`、`client.connect`、`client.connect_failed`、`client.stage_header`、`client.stage_recv`、`client.raw_recv`、`client.stage_done`、`client.stage_invalid`、`client.fin_observed`。日志只记长度、计数与 SHA-256 前 8 位，不写完整 stage2 字节或文件内容。

一条虚构的成功流程日志示例（时间戳与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.100Z","level":"INFO","component":"sliver-tcp-stager-lab","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: host=127.0.0.1 port=1234 name=cskf-lab-tcp-stager shellcode=./payload/stage2-test.bin mode=server prepend_size=true raw=false log_level=INFO"}
{"ts":"2026-12-22T08:00:00.110Z","level":"INFO","component":"sliver-tcp-stager-lab","event":"payload.loaded","session_id":"","task_id":"","rc":0,"msg":"stage2 test payload loaded: bytes=4096 sha256_prefix=1a2b3c4d5e6f7788 path=./payload/stage2-test.bin","bytes":4096}
{"ts":"2026-12-22T08:00:00.112Z","level":"INFO","component":"sliver-tcp-stager-lab","event":"stage.prepared","session_id":"","task_id":"","rc":0,"msg":"stage ready: raw_bytes=4096 wire_bytes=4100 prepend_size=true","bytes":4100}
{"ts":"2026-12-22T08:00:00.115Z","level":"INFO","component":"sliver-tcp-stager-lab","event":"listener.start","session_id":"","task_id":"","rc":0,"msg":"Starting Raw TCP listener on 127.0.0.1:1234","remote_addr":"127.0.0.1:1234"}
{"ts":"2026-12-22T08:00:00.120Z","level":"INFO","component":"sliver-tcp-stager-lab","event":"job.added","session_id":"","task_id":"","rc":0,"msg":"Job 1 (tcp) started: profile=cskf-lab-tcp-stager port=1234 description=Raw TCP listener (stager only)","remote_addr":"127.0.0.1:1234"}
{"ts":"2026-12-22T08:00:01.200Z","level":"INFO","component":"sliver-tcp-stager-lab","event":"stage.write","session_id":"","task_id":"","rc":0,"msg":"stage2 written; closing connection","remote_addr":"127.0.0.1:54321","bytes":4100,"duration_ms":0}
{"ts":"2026-12-22T08:00:01.210Z","level":"INFO","component":"sliver-tcp-stager-lab","event":"client.stage_done","session_id":"","task_id":"","rc":0,"msg":"stage2 received: bytes=4096 sha256_prefix=1a2b3c4d5e6f7788 no_exec=1","remote_addr":"127.0.0.1:1234","bytes":4096}
```
条件：日志写到 `stderr`，隔离靶场中重定向到仅当前用户可读写的受控文件，用完删除；每行可用 `jq -c .` 校验；示例地址、端口、摘要与时间戳均为回环/占位或虚构值。
检测/噪声：日志是程序自产记录，不是系统遥测；按 `event`、`rc`、`err`、`remote_addr` 与 `bytes` 对照抓包与主机侧事件，`listener.accept_failed` 只说明 accept 调用出错，不能单独定性恶意。

| 退出码 | 短码 | 本卡程序返回场景 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`gen` 写出测试载荷；`client` 按长度前缀或 `--raw` 收满 stage2 且无额外字节；`server` 收到 SIGINT/SIGTERM 后 Job 清理与 accept 退出完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、`stager_port` 或 `--gen-size` 越界、`stager_host` 非回环、`stager_name` 非法、路径含 `..` 或超长、`log_level`/`mode` 非法、选项与模式不匹配、显式 `--config`/`CSKF_CONFIG` 不存在、`<STAGER_SHELLCODE_FILE>` 缺失（`E_NOT_FOUND`）、stage2 文件为空或超 16 MiB |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 监听绑定失败（非权限）、客户端连接被拒/重置、截断读取、监听或连接超时（`E_TIMEOUT`）、Job 停止等待超时（`E_TIMEOUT`）、测试载荷读写的非权限错误（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容（`E_JSON`）；字段类型不符或数值解析失败（`E_VERIFY`）；长度前缀为 0 或超过 16 MiB、stage2 后出现额外字节（`E_FRAME`） |
| 4 | `E_PERM` | 配置文件读取/stat 被拒、监听端口绑定被拒（EACCES/EPERM）、测试载荷文件读取或写入/建目录被拒 |

构建：`go build -o TCP分阶段载荷投递 TCP分阶段载荷投递.go`（Go 1.21+；在隔离靶场临时目录执行，编译产物不提交；Windows 可加 `.exe` 后缀）。

校验：`TCP分阶段载荷投递 --selftest`（只读校验前缀布局、长度解析、错误分类与回环/名称/路径规则，不监听、不联网、不写文件，退出 0 表示通过）与 `jq -e . cskf.json >/dev/null`；另可 `gofmt -l TCP分阶段载荷投递.go` 核对无格式差异。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序排列，去掉各块首行段标注注释后按序拼合即得 `TCP分阶段载荷投递.go`。

### 1. 文件头、依赖、默认值与配置/作业结构

本段给出 `TCP分阶段载荷投递.go` 的用途边界、标准库依赖、回环默认值、阶段文件与超时常量、合并后配置 `Config`、模拟 `core.Job` 的 `labJob` 与携带 D02 退出码的 `cardError`。`labJob` 只保存监听器元数据与关闭信号通道，不含会话/任务字段；所有默认值只用于本机回环。

```go
// TCP分阶段载荷投递.go 第 1/13 段：文件头、依赖、默认值与配置/作业结构
// Sliver TCP stager 分阶段载荷投递实验程序（R-C2X-77）—— 仅用于已授权隔离靶场与本机回环。
// 对照 Sliver 提交 42770b9 的 server/c2/tcp-stager.go、server/c2/jobs.go 与 Stagers.md：
//   StartTCPStagerListenerJob -> StartTCPListener(net.Listen + go acceptConnections)
//   -> acceptConnections(ln.Accept；Op=="accept" 退出，其余记错继续) -> handleConnection(Write + Close)。
// 配置：命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值（D02 第 3 节）；日志：stderr JSON Lines（D02 第 4 节）。
// 边界：仅绑定回环、仅发送/接收本机生成的测试载荷；无任务循环、无会话状态、不执行收到的字节。
package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"os/signal"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"
)

// 默认值仅用于隔离靶场回环；构建期可用 -ldflags "-X main.defaultStagerHost=..." 覆盖。
var (
	defaultStagerHost          = "127.0.0.1"
	defaultStagerPort          = 1234
	defaultStagerName          = "cskf-lab-tcp-stager"
	defaultStagerShellcodeFile = "./payload/stage2-test.bin"
	defaultLogLevel            = "INFO"
)

const (
	defaultConfigPath = "./cskf.json"
	maxConfigBytes    = 1048576
	maxStageFileBytes = 16 * 1024 * 1024 // D02 <SHELLCODE_FILE> 上限 16 MiB
	minTestPayload    = 256
	maxTestPayload    = 1048576
	ioTimeout         = 5 * time.Second
)

// logMu 串行化 stderr 日志写入，避免并发 goroutine 的整行交错。
var (
	logMu     sync.Mutex
	gLogLevel = 1 // 0=DEBUG,1=INFO,2=WARN,3=ERROR；配置加载后更新
)

// Config 保存四层合并后的实验配置；Mode 取 server/client/gen/selftest。
type Config struct {
	Host            string // <STAGER_HOST>，仅允许本机回环地址
	Port            uint16 // <STAGER_PORT>，监听/连接端口
	Name            string // <STAGER_NAME>，作业 ProfileName 与显示名
	ShellcodeFile   string // <STAGER_SHELLCODE_FILE>，本机测试 stage2 字节文件
	LogLevel        string // <LOG_LEVEL>，DEBUG/INFO/WARN/ERROR
	Mode            string // server / client / gen / selftest
	PrependSize     bool   // server 模式：对应 stage-listener --prepend-size，4 字节小端长度前缀
	Raw             bool   // client 模式：不读长度前缀，读到 EOF
	TestPayloadSize int    // gen 模式：生成测试载荷字节数
}

// labJob 模拟 core.Job：TCP stager 监听器只保留元数据与监听器句柄，不含会话或任务状态。
type labJob struct {
	ID          int64
	Name        string        // 上游固定 "TCP"
	Description string        // 上游 "Raw TCP listener (stager only)"
	Protocol    string        // 上游 "tcp"
	Port        uint16
	ProfileName string        // 上游把 name 参数写入 ProfileName
	JobCtrl     chan bool     // 与上游一致：停止时向 JobCtrl 发送信号
	listener    net.Listener  // 关闭路径调用 ln.Close() 终止 accept 循环
	acceptDone  chan struct{} // 实验补充：accept 循环退出后关闭，供优雅停止等待
	stopped     chan struct{} // 实验补充：JobCtrl 清理 goroutine 完成后关闭
}

// cardError 携带 D02 退出码分类（0–4）与错误短码，main 据此写 fatal 日志并退出。
type cardError struct {
	code   int
	short  string
	detail string
}

// Error 按「短码: 说明」输出，便于写入日志 err 字段；不含载荷内容。
func (e *cardError) Error() string { return e.short + ": " + e.detail }

// newErr 构造受控错误；调用方保证 code 与 short 符合 D02 第 5.1 节映射。
func newErr(code int, short, detail string) *cardError {
	return &cardError{code: code, short: short, detail: detail}
}
```
条件：见卡头前提；本段另需 Go 1.21+ 工具链，仅使用标准库；所有默认值均为回环隔离靶场占位。
检测/噪声：无独立行为，随主流程（配置加载、载荷准备、监听与客户端连接）触发；本段只有编译声明与静态存储，不产生文件、网络或进程事件。

### 2. JSON Lines 日志与退出码映射

本段实现 D02 日志与退出码基础：`levelOf` 映射级别阈值，`exitOf`/`exitCodeOf` 归类退出码，`truncateBytes`/`jsonEscape`/`utcNow` 负责字段裁剪、转义与 UTC 毫秒时间戳，`logEvent` 在互斥锁内写单行 JSON Lines 到 `stderr`。本传输没有会话与任务上下文，调用方 `session_id` 与 `task_id` 恒传空串。

```go
// TCP分阶段载荷投递.go 第 2/13 段：JSON Lines 日志与退出码映射
// levelOf：把 DEBUG/INFO/WARN/ERROR 映射为 0..3 阈值；非法枚举返回 -1，由配置校验按 E_ARG 拒绝。
func levelOf(s string) int {
	switch s {
	case "DEBUG":
		return 0
	case "INFO":
		return 1
	case "WARN":
		return 2
	case "ERROR":
		return 3
	default:
		return -1
	}
}

// exitOf：按 D02 第 5.1 节把错误短码映射为退出码分类；未知短码按 E_INTERNAL(2) 兜底。
func exitOf(short string) int {
	switch short {
	case "E_ARG", "E_NOT_FOUND":
		return 1
	case "E_NET", "E_TIMEOUT", "E_RATE_LIMIT", "E_INTERNAL":
		return 2
	case "E_VERIFY", "E_FRAME", "E_JSON", "E_VERSION", "E_TYPE", "E_FRAG":
		return 3
	case "E_PERM", "E_AUTH":
		return 4
	default:
		return 2
	}
}

// exitCodeOf：从 error 提取 cardError 的退出码；普通 error 归 E_INTERNAL(2)，不把网络失败返回 0。
func exitCodeOf(err error) int {
	// 受控错误携带 code 与 short；errors.As 兼容被包装的错误
	var ce *cardError
	if errors.As(err, &ce) {
		return ce.code
	}
	return 2
}

// truncateBytes：按字节截断文本到上限，避免日志字段超过 D02 约定长度；不保证截断处 UTF-8 完整。
func truncateBytes(s string, max int) string {
	if len(s) <= max {
		return s
	}
	return s[:max]
}

// jsonEscape：按 RFC 8259 转义日志字符串中的引号、反斜杠与控制字符；UTF-8 多字节原样保留。
func jsonEscape(s string) string {
	var out strings.Builder
	for _, r := range s {
		switch r {
		case '"':
			out.WriteString("\\\"")
		case '\\':
			out.WriteString("\\\\")
		case '\n':
			out.WriteString("\\n")
		case '\r':
			out.WriteString("\\r")
		case '\t':
			out.WriteString("\\t")
		default:
			// 其余控制字符转 \u00XX，可见字符与 UTF-8 多字节原样写入
			if r < 0x20 {
				fmt.Fprintf(&out, "\\u%04x", r)
			} else {
				out.WriteRune(r)
			}
		}
	}
	return out.String()
}

// utcNow：取系统时钟生成 RFC 3339 UTC 毫秒时间戳（带 Z），与 D02 第 4 节示例一致。
func utcNow() string {
	return time.Now().UTC().Format("2006-01-02T15:04:05.000Z")
}

// logEvent：按 D02 第 4 节向 stderr 写一行 JSON Lines；低于 gLogLevel 的事件直接丢弃。
// 输入为级别名、事件名、session_id、task_id、rc、msg 与可选 err/remote_addr/bytes/duration_ms；
// 不适用字段传空串或 -1。本传输无会话与任务上下文，调用方 session_id 与 task_id 恒传空串。
// 失败分支：级别非法或低于阈值时不写；写 stderr 失败不影响退出码。
func logEvent(level, event, sessionID, taskID string, rc int, msg, errText, remote string, bytesLen, durMs int) {
	lv := levelOf(level)
	// 非法级别名或低于当前阈值直接返回，避免格式错误与噪声
	if lv < 0 || lv < gLogLevel {
		return
	}
	// 固定字段按 D02 4.1 拼装；component 全卡固定为 sliver-tcp-stager-lab
	line := "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + level +
		"\",\"component\":\"sliver-tcp-stager-lab\",\"event\":\"" + event +
		"\",\"session_id\":\"" + jsonEscape(sessionID) + "\",\"task_id\":\"" + jsonEscape(taskID) +
		"\",\"rc\":" + strconv.Itoa(rc) + ",\"msg\":\"" + jsonEscape(truncateBytes(msg, 256)) + "\""
	// 可选字段仅在适用时出现，不写 null 占位
	if errText != "" {
		line += ",\"err\":\"" + jsonEscape(truncateBytes(errText, 256)) + "\""
	}
	if remote != "" {
		line += ",\"remote_addr\":\"" + jsonEscape(truncateBytes(remote, 96)) + "\""
	}
	if bytesLen >= 0 {
		line += ",\"bytes\":" + strconv.Itoa(bytesLen)
	}
	if durMs >= 0 {
		line += ",\"duration_ms\":" + strconv.Itoa(durMs)
	}
	// 互斥锁保证并发连接 goroutine 写入时整行不交错
	logMu.Lock()
	defer logMu.Unlock()
	fmt.Fprintln(os.Stderr, line+"}")
}
```
条件：见卡头前提；本段另需 `stderr` 可写；日志写失败不影响退出码，日志不含完整载荷、令牌或配置文件内容。
检测/噪声：无独立行为，随主流程（配置、载荷、监听、连接与客户端流程）触发；日志为本程序自产记录而非系统遥测。

### 3. 严格 JSON 解析与配置文件读取

本段实现 `parseStrictObject` 与 `loadConfigFile`：先用 `utf8.Valid`、BOM 与 1 MiB 上限检查原始字节，再用 `encoding/json.Decoder` 的 token 流要求顶层为对象、拒绝重复键与尾随内容，最后把每个顶层字段保存为 `json.RawMessage` 供合并阶段按类型解析。默认配置不存在时跳过文件层并记 `WARN`；显式指定不存在归 `E_ARG`，权限被拒归 `E_PERM`。

```go
// TCP分阶段载荷投递.go 第 3/13 段：严格 JSON 解析与配置文件读取
// parseStrictObject：校验并解析顶层 JSON 对象；输入原始字节，返回键到原始值映射。
// 失败分支：BOM、非 UTF-8、超 1 MiB、顶层非对象、重复键、语法错误或尾随内容均返回 error，调用方归 E_JSON。
func parseStrictObject(data []byte) (map[string]json.RawMessage, error) {
	// BOM 与非法 UTF-8 在 JSON 解析前拒绝，避免 encoding/json 静默替换字符
	if len(data) >= 3 && data[0] == 0xEF && data[1] == 0xBB && data[2] == 0xBF {
		return nil, errors.New("UTF-8 BOM not allowed")
	}
	if len(data) > maxConfigBytes {
		return nil, errors.New("config exceeds 1 MiB")
	}
	if !utf8.Valid(data) {
		return nil, errors.New("invalid UTF-8")
	}
	dec := json.NewDecoder(bytes.NewReader(data))
	dec.UseNumber()
	// 首个 token 必须是对象的左花括号，数组/标量/空文件都拒绝
	tok, err := dec.Token()
	if err != nil {
		return nil, err
	}
	if d, ok := tok.(json.Delim); !ok || d != '{' {
		return nil, errors.New("top-level must be object")
	}
	out := make(map[string]json.RawMessage)
	for dec.More() {
		// 键必须是字符串，重复键按 E_JSON 拒绝
		kt, err := dec.Token()
		if err != nil {
			return nil, err
		}
		key, ok := kt.(string)
		if !ok {
			return nil, errors.New("object key must be string")
		}
		if _, dup := out[key]; dup {
			return nil, fmt.Errorf("duplicate key %q", key)
		}
		// 值先按 RawMessage 保留语法，字段类型在四层合并阶段按字段校验
		var raw json.RawMessage
		if err := dec.Decode(&raw); err != nil {
			return nil, err
		}
		out[key] = raw
	}
	// 消费对象右花括号，并要求其后只剩空白（下一次 Token 返回 io.EOF）
	if _, err := dec.Token(); err != nil {
		return nil, err
	}
	if _, err := dec.Token(); err != io.EOF {
		return nil, errors.New("trailing content")
	}
	return out, nil
}

// loadConfigFile：读取 JSON 配置文件；explicit 为真时文件缺失归 E_ARG，为假时缺失跳过文件层。
// 失败分支：权限拒绝 E_PERM(4)，读文件其他错误 E_INTERNAL(2)，解析/编码/超限错误 E_JSON(3)。
func loadConfigFile(path string, explicit bool) (map[string]json.RawMessage, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			// 显式 --config 或 CSKF_CONFIG 必须存在；默认 ./cskf.json 缺失只记 WARN 并跳过
			if explicit {
				return nil, newErr(1, "E_ARG", "explicit config not found")
			}
			logEvent("WARN", "config.load", "", "", 0, "default config missing; skipped",
				"E_NOT_FOUND: default ./cskf.json absent", "", -1, -1)
			return map[string]json.RawMessage{}, nil
		}
		if errors.Is(err, os.ErrPermission) {
			return nil, newErr(4, "E_PERM", "config read denied")
		}
		return nil, newErr(2, "E_INTERNAL", "config open failed")
	}
	// 文件层同样限制 1 MiB，避免解析超大配置
	if len(data) > maxConfigBytes {
		return nil, newErr(3, "E_JSON", "config exceeds 1 MiB")
	}
	obj, err := parseStrictObject(data)
	if err != nil {
		return nil, newErr(3, "E_JSON", err.Error())
	}
	return obj, nil
}
```
条件：见卡头前提；本段为本地文件读取与内存 JSON 解析，默认配置缺失时仅记 `WARN`；显式配置不存在时退出 1，不进入文件载荷或网络操作。
检测/噪声：读取 `cskf.json` 属普通文件访问；解析阶段不监听端口、不连接对端、不读取 stage2 文件内容。

### 4. 命令行解析、用法与校验辅助

本段定义 `cliValues` 保存命令行显式值与开关，`usage` 打印本卡选项，`parseArgs` 顺序解析 `--help`、`--selftest`、`--config`、`--mode`、四个 `<STAGER_*>` 选项、`--log-level`、`--prepend-size`、`--raw` 与 `--gen-size`；末尾四个纯函数 `isLoopbackHost`/`validStagerName`/`hasParentDir`/`validLabPath` 供配置校验判断回环主机、作业名与文件路径。未知参数、缺值与 `--gen-size` 越界归 `E_ARG`；`--help` 打印用法后退出 0。

```go
// TCP分阶段载荷投递.go 第 4/13 段：命令行解析、用法与校验辅助
// cliValues：保存命令行显式值；values 的键与 JSON 字段名一致，布尔开关与 gen 大小单独记录。
type cliValues struct {
	values         map[string]string
	configPath     string
	explicitConfig bool
	prependSize    bool
	raw            bool
	hasGenSize     bool
	genSize        int
}

// usage：向 stdout 打印本卡命令行用法与四层配置优先级说明，无输入/返回值。
func usage() {
	fmt.Printf("Sliver TCP stager lab (R-C2X-77) - loopback lab only, no real target\n" +
		"  --config <file>                 JSON config (CLI > CSKF_* env > JSON > default)\n" +
		"  --mode <mode>                   server|client|gen|selftest (default server)\n" +
		"  --stager-host <host>            loopback host: 127.0.0.1|::1|localhost\n" +
		"  --stager-port <port>            TCP stager port 1..65535 (default 1234)\n" +
		"  --stager-name <name>            job ProfileName 1..64 chars (default cskf-lab-tcp-stager)\n" +
		"  --stager-shellcode-file <path>  local test stage2 bytes (default ./payload/stage2-test.bin)\n" +
		"  --log-level <LEVEL>             DEBUG|INFO|WARN|ERROR\n" +
		"  --prepend-size                  server: prepend 4-byte LE stage size (mirrors stage-listener --prepend-size)\n" +
		"  --raw                           client: read stage until EOF instead of 4-byte size prefix\n" +
		"  --gen-size <bytes>              gen: test payload size 256..1048576 (default 4096)\n" +
		"  --selftest                      read-only selftest; no listener, no network, no file writes\n" +
		"  --help                          print this message\n")
}

// parseArgs：顺序解析 argv；未知参数、缺值、--gen-size 越界归 E_ARG，--help 打印用法后退出 0。
func parseArgs(args []string) (*cliValues, error) {
	c := &cliValues{values: map[string]string{}}
	for i := 0; i < len(args); i++ {
		a := args[i]
		// need 读取当前选项的下一个参数；缺值返回 E_ARG，并前移外层游标跳过该值
		need := func() (string, error) {
			if i+1 >= len(args) {
				return "", newErr(1, "E_ARG", "missing value for "+a)
			}
			i++
			return args[i], nil
		}
		// 按选项名分派；未知选项不静默忽略，归 E_ARG
		switch a {
		case "--help":
			usage()
			os.Exit(0)
		case "--selftest":
			c.values["mode"] = "selftest"
		case "--prepend-size":
			c.prependSize = true
		case "--raw":
			c.raw = true
		case "--config":
			v, err := need()
			if err != nil {
				return nil, err
			}
			// 显式配置路径标记为必须存在，缺失时与默认配置区分
			c.configPath = v
			c.explicitConfig = true
		case "--mode", "--stager-host", "--stager-port", "--stager-name", "--stager-shellcode-file", "--log-level":
			v, err := need()
			if err != nil {
				return nil, err
			}
			// 选项名去掉 -- 并把 - 换成 _ 即对应 JSON 字段名
			key := strings.ReplaceAll(strings.TrimPrefix(a, "--"), "-", "_")
			c.values[key] = v
		case "--gen-size":
			v, err := need()
			if err != nil {
				return nil, err
			}
			// 解析无符号十进制并校验 256..1048576，非法或越界归 E_ARG
			n, perr := strconv.ParseUint(v, 10, 32)
			if perr != nil || n < minTestPayload || n > maxTestPayload {
				return nil, newErr(1, "E_ARG", "gen_size out of range 256..1048576")
			}
			c.genSize = int(n)
			c.hasGenSize = true
		default:
			return nil, newErr(1, "E_ARG", "unknown argument: "+a)
		}
	}
	return c, nil
}

// isLoopbackHost：判断主机是否为本机回环写法；实验程序只接受 127.0.0.1、::1 与 localhost。
func isLoopbackHost(host string) bool {
	h := strings.ToLower(strings.TrimSpace(host))
	return h == "127.0.0.1" || h == "::1" || h == "localhost"
}

// validStagerName：<STAGER_NAME> 取 1..64 字符，仅 [A-Za-z0-9._-]；对应 job.ProfileName，拒绝空名与控制字符。
func validStagerName(name string) bool {
	if len(name) == 0 || len(name) > 64 {
		return false
	}
	for _, c := range name {
		if !((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-') {
			return false
		}
	}
	return true
}

// hasParentDir：检查路径是否含 .. 段，避免实验文件写出工作目录或指向其他目录。
func hasParentDir(p string) bool {
	for _, part := range strings.FieldsFunc(p, func(r rune) bool { return r == '/' || r == '\\' }) {
		if part == ".." {
			return true
		}
	}
	return false
}

// validLabPath：<STAGER_SHELLCODE_FILE> 取 1..260 字符且不含 .. 段；空路径或越界返回 false。
func validLabPath(p string) bool {
	return len(p) > 0 && len(p) <= 260 && !hasParentDir(p)
}
```
条件：见卡头前提；本段只读 `argv`，不读配置文件、不创建文件、不监听端口；`--help` 打印用法后直接退出 0。
检测/噪声：无独立可观测行为，随主流程（配置合并）触发；非法参数由 `main` 记 `fatal` 日志并返回退出码 1。

### 5. 四层配置合并与回环边界校验

本段由 `resolveConfig` 按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值` 合并 `stager_host`、`stager_port`、`stager_name`、`stager_shellcode_file`、`log_level` 与 `mode`。合并后调用上一段的校验辅助统一检查回环主机、名称字符集、路径不含 `..` 且不超 260 字符、日志级别与模式枚举，并拒绝与模式不匹配的 `--prepend-size`/`--raw`/`--gen-size`。所有检查都在读取载荷或绑定端口之前完成。

```go
// TCP分阶段载荷投递.go 第 5/13 段：四层配置合并与边界校验
// resolveConfig：完成四层配置合并与校验，返回 Config 或带 D02 短码的 cardError。
// 失败分支：显式配置缺失 E_ARG(1)、读文件被拒 E_PERM(4)、JSON 错误 E_JSON(3)、字段类型/数值解析错 E_VERIFY(3)、
// 越界或模式/选项冲突 E_ARG(1)。
func resolveConfig(args []string) (*Config, error) {
	// 1) 命令行解析；未知参数/缺值/--gen-size 越界在 parseArgs 内归 E_ARG
	cli, err := parseArgs(args)
	if err != nil {
		return nil, err
	}
	// 2) 配置路径：--config > CSKF_CONFIG > 默认 ./cskf.json；CLI 或环境变量任一存在即视为显式配置
	cfgPath := defaultConfigPath
	if envCfg := os.Getenv("CSKF_CONFIG"); envCfg != "" {
		cfgPath = envCfg
		cli.explicitConfig = true
	}
	if cli.configPath != "" {
		cfgPath = cli.configPath
		cli.explicitConfig = true
	}
	js := map[string]json.RawMessage{}
	if cli.explicitConfig {
		// 显式配置缺失/不可读/格式错立即返回；不进入后续合并
		js, err = loadConfigFile(cfgPath, true)
		if err != nil {
			return nil, err
		}
	} else if _, statErr := os.Stat(cfgPath); statErr == nil {
		// 默认配置存在才解析；不存在则跳过文件层
		js, err = loadConfigFile(cfgPath, false)
		if err != nil {
			return nil, err
		}
	} else if !errors.Is(statErr, os.ErrNotExist) {
		// stat 遇到权限或其他错误不静默跳过，按权限拒绝退出 4
		return nil, newErr(4, "E_PERM", "config stat denied")
	}
	// 3) 未知字段只记数量告警，不打印字段值；已知字段名与 JSON 字段表一致
	known := map[string]bool{"stager_host": true, "stager_port": true, "stager_name": true,
		"stager_shellcode_file": true, "log_level": true, "mode": true}
	unknown := 0
	for k := range js {
		if !known[k] {
			unknown++
		}
	}
	if unknown > 0 {
		logEvent("WARN", "config.load", "", "", 0, fmt.Sprintf("unknown config fields ignored: %d", unknown), "", "", -1, -1)
	}
	var firstErr error
	// pickStr：按 CLI > 环境变量 > JSON 字符串 > 默认值取值；JSON 非字符串记 E_VERIFY
	pickStr := func(key, env, def string) string {
		if firstErr != nil {
			return def
		}
		// 命令行显式值优先于环境变量与 JSON
		if v, ok := cli.values[key]; ok {
			return v
		}
		// 环境变量键为 CSKF_ 加字段名大写；空串按未设置处理
		if v := os.Getenv(env); v != "" {
			return v
		}
		if raw, ok := js[key]; ok {
			// 字段类型不符（非字符串）按 E_VERIFY 拒绝，不能静默丢弃
			if len(raw) == 0 || raw[0] != '"' {
				firstErr = newErr(3, "E_VERIFY", key+" must be a string")
				return def
			}
			var s string
			// 字符串 JSON 语法错误归 E_JSON，与类型错误区分
			if err := json.Unmarshal(raw, &s); err != nil {
				firstErr = newErr(3, "E_JSON", "bad string field "+key)
				return def
			}
			return s
		}
		return def
	}
	// pickUint：按同一优先级取无符号整数；解析/类型失败归 E_VERIFY，越界归 E_ARG
	pickUint := func(key, env string, def, lo, hi uint64) uint64 {
		if firstErr != nil {
			return def
		}
		// 按优先级确定数值文本来源；JSON 分支单独按数字解析
		var text string
		switch {
		case cli.values[key] != "":
			text = cli.values[key]
		case os.Getenv(env) != "":
			text = os.Getenv(env)
		default:
			if raw, ok := js[key]; ok {
				// JSON 字符串或非数字值不接受，归 E_VERIFY
				if len(raw) == 0 || raw[0] == '"' {
					firstErr = newErr(3, "E_VERIFY", key+" must be a number")
					return def
				}
				var n uint64
				// 负号、小数、溢出等解码失败统一归 E_VERIFY
				if err := json.Unmarshal(raw, &n); err != nil {
					firstErr = newErr(3, "E_VERIFY", "invalid integer "+key)
					return def
				}
				// 合法数字仍须落在字段范围，否则归 E_ARG
				if n < lo || n > hi {
					firstErr = newErr(1, "E_ARG", key+" out of range")
					return def
				}
				return n
			}
			return def
		}
		// 命令行/环境变量按十进制无符号整数解析；前导符号或非数字归 E_VERIFY
		n, err := strconv.ParseUint(text, 10, 64)
		if err != nil {
			firstErr = newErr(3, "E_VERIFY", "invalid integer "+key)
			return def
		}
		if n < lo || n > hi {
			firstErr = newErr(1, "E_ARG", key+" out of range")
			return def
		}
		return n
	}
	// 4) 依次合并六个字段；firstErr 只记录首次失败，后续 pick 调用直接返回默认值
	host := pickStr("stager_host", "CSKF_STAGER_HOST", defaultStagerHost)
	shellcodeFile := pickStr("stager_shellcode_file", "CSKF_STAGER_SHELLCODE_FILE", defaultStagerShellcodeFile)
	logLevel := pickStr("log_level", "CSKF_LOG_LEVEL", defaultLogLevel)
	mode := pickStr("mode", "CSKF_MODE", "server")
	name := pickStr("stager_name", "CSKF_STAGER_NAME", defaultStagerName)
	port := pickUint("stager_port", "CSKF_STAGER_PORT", uint64(defaultStagerPort), 1, 65535)
	if firstErr != nil {
		return nil, firstErr
	}
	// 5) 语义与安全边界校验，全部在进入网络/文件操作前完成
	if !isLoopbackHost(host) {
		return nil, newErr(1, "E_ARG", "stager_host must be loopback (127.0.0.1, ::1, localhost)")
	}
	if !validStagerName(name) {
		return nil, newErr(1, "E_ARG", "stager_name invalid (1..64 chars of A-Za-z0-9._-)")
	}
	if !validLabPath(shellcodeFile) {
		return nil, newErr(1, "E_ARG", "stager_shellcode_file invalid (1..260 chars, no '..')")
	}
	if levelOf(logLevel) < 0 {
		return nil, newErr(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
	}
	if mode != "server" && mode != "client" && mode != "gen" && mode != "selftest" {
		return nil, newErr(1, "E_ARG", "mode must be server/client/gen/selftest")
	}
	// 选项与模式绑定：--prepend-size 是服务端监听参数，--raw 是客户端读取参数，--gen-size 仅 gen 使用
	if cli.prependSize && mode != "server" {
		return nil, newErr(1, "E_ARG", "--prepend-size is only valid in server mode")
	}
	if cli.raw && mode != "client" {
		return nil, newErr(1, "E_ARG", "--raw is only valid in client mode")
	}
	if cli.hasGenSize && mode != "gen" {
		return nil, newErr(1, "E_ARG", "--gen-size is only valid in gen mode")
	}
	// gen 大小默认 4096；parseArgs 已校验显式 --gen-size 的 256..1048576 范围
	genSize := 4096
	if cli.hasGenSize {
		genSize = cli.genSize
	}
	// 6) 所有字段与边界均通过后返回不可变配置；后续运行期不再读取命令行/环境变量
	return &Config{Host: host, Port: uint16(port), Name: name, ShellcodeFile: shellcodeFile, LogLevel: logLevel,
		Mode: mode, PrependSize: cli.prependSize, Raw: cli.raw, TestPayloadSize: genSize}, nil
}
```
条件：见卡头前提；本段只读参数、环境变量与可选 JSON 配置文件，并调用 `logEvent` 记未知字段数量；不读取 stage2、不创建目录、不绑定端口、不发起网络连接。
检测/噪声：`config.load` WARN 只在 JSON 出现未知字段时产生且只含数量；合并阶段无文件写入与网络行为，拒绝的配置由 `main` 记 `fatal` 后直接退出。

### 6. 长度前缀变换与本机测试载荷

本段实现监听前的字节准备与测试载荷生成：`prependPayloadSize` 对照上游把 `uint32` 长度以小端写入 4 字节前缀，`buildStageBytes` 按 `--prepend-size` 决定是否加前缀；`loadShellcodeFile` 读取 `<STAGER_SHELLCODE_FILE>` 并校验 1 B–16 MiB；`buildTestPayload` 生成带固定标记的确定性非可执行测试字节；`writeTestPayload` 在 `gen` 模式下创建父目录并以 0600 写入文件。上游 `GenerateStage` 的压缩与 AES/RC4 加密不在本段复刻。

```go
// TCP分阶段载荷投递.go 第 6/13 段：长度前缀变换与本机测试载荷
// prependPayloadSize：对照 rpc-generate.go 的 prependPayloadSize，4 字节小端 uint32 长度 + payload。
func prependPayloadSize(payload []byte) []byte {
	// 长度字段只计 payload 字节，不含 4 字节头；16 MiB 上限保证 uint32 不溢出
	lenBuf := make([]byte, 4)
	binary.LittleEndian.PutUint32(lenBuf, uint32(len(payload)))
	// 复制到新切片，避免 append 复用或修改调用方缓冲区
	out := make([]byte, 0, 4+len(payload))
	out = append(out, lenBuf...)
	out = append(out, payload...)
	return out
}

// buildStageBytes：按 --prepend-size 决定是否加长度前缀；对照上游在作业创建前完成 stage 变换。
// 输入原始 payload 与是否前置长度；输出发送给客户端的最终字节，无失败分支。
func buildStageBytes(payload []byte, prepend bool) []byte {
	// 未开启 --prepend-size 时直接发送原字节（上游 StartTCPStagerListenerJob 收到什么就写什么）
	if !prepend {
		return payload
	}
	return prependPayloadSize(payload)
}

// loadShellcodeFile：读本机测试 stage2 文件并校验 1 B–16 MiB；返回字节或 cardError。
// 失败分支：不存在 E_NOT_FOUND(1)、权限 E_PERM(4)、其他读错误 E_INTERNAL(2)、空文件或超限 E_ARG(1)。
func loadShellcodeFile(path string) ([]byte, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		// 缺失时提示先运行 --mode gen 生成本机测试载荷
		if errors.Is(err, os.ErrNotExist) {
			return nil, newErr(1, "E_NOT_FOUND", "stage2 file not found; run --mode gen first")
		}
		if errors.Is(err, os.ErrPermission) {
			return nil, newErr(4, "E_PERM", "stage2 file read denied")
		}
		return nil, newErr(2, "E_INTERNAL", "stage2 file read failed")
	}
	// 与 D02 <SHELLCODE_FILE> 约束一致：1 B–16 MiB，空文件与超限均不接受
	if len(data) == 0 || len(data) > maxStageFileBytes {
		return nil, newErr(1, "E_ARG", fmt.Sprintf("stage2 size %d outside 1..%d", len(data), maxStageFileBytes))
	}
	return data, nil
}

// buildTestPayload：生成确定性测试字节（标记字符串 + xorshift 填充），只用于本机传输教学，不是可执行 shellcode。
// 输入 size（256..1048576）；返回定长字节切片，同一 size 每次输出一致，无失败分支。
func buildTestPayload(size int) []byte {
	buf := make([]byte, size)
	// 写入固定标记，便于在抓包或十六进制查看时确认是本卡测试载荷
	marker := []byte("CSKF-LAB-STAGE2-TEST-ONLY")
	copy(buf, marker)
	x := uint32(0x5A17C0DE)
	// 从标记之后填充伪随机字节，保证不同位置可区分且每次运行一致；不包含可执行指令序列
	for i := len(marker); i < len(buf); i++ {
		x ^= x << 13
		x ^= x >> 17
		x ^= x << 5
		buf[i] = byte(x)
	}
	return buf
}

// writeTestPayload：把测试字节写到 <STAGER_SHELLCODE_FILE>，必要时创建父目录，权限 0600。
// 失败分支：创建目录或写文件失败返回 E_PERM(4)；调用方据此退出。无返回值之外的副作用。
func writeTestPayload(path string, payload []byte) error {
	// 父目录可能是 ./payload 或绝对目录；只创建路径中的父目录，不触碰其他位置
	if dir := filepath.Dir(path); dir != "" && dir != "." {
		if err := os.MkdirAll(dir, 0700); err != nil {
			return newErr(4, "E_PERM", "create payload dir denied")
		}
	}
	// 测试载荷非敏感但仍按 0600 写入，避免被其他本地用户改写后用于投递实验
	if err := os.WriteFile(path, payload, 0600); err != nil {
		return newErr(4, "E_PERM", "write stage2 test payload failed")
	}
	return nil
}
```
条件：见卡头前提；`gen` 模式在 `<STAGER_SHELLCODE_FILE>` 写入本机测试字节并创建父目录；`server` 模式读取同一路径；路径已在配置阶段限制为 1–260 字符且不含 `..`。
检测/噪声：`gen` 对测试载荷文件创建/写入可被 Sysmon 11（FileCreate）或文件审计看到，属测试准备噪声；`loadShellcodeFile` 只读文件，不执行其中任何字节；`prependPayloadSize` 与 `buildTestPayload` 是纯内存计算。

### 7. 监听、accept 循环与连接写出

本段对照 `tcp-stager.go` 实现监听与连接处理：`classifyListenError` 与 `isAcceptOpError` 分别归类绑定错误和 accept 退出条件；`startTCPListener` 记启动日志、`net.Listen("tcp", ...)` 绑定并后台 `go acceptConnections`；`acceptConnections` 循环 `ln.Accept`，遇 `Op == "accept"` 的 `*net.OpError` 退出，其余错误记日志继续；`handleConnection` 记两条日志后一次性 `conn.Write(data)` 并立即 `conn.Close()`，对写错误与短写只记 WARN 不改变关闭动作。

```go
// TCP分阶段载荷投递.go 第 7/13 段：监听、accept 循环与连接写出
// classifyListenError：把 net.Listen 错误归类为 D02 退出码与短码；EACCES/EPERM 归 E_PERM(4)，其余归 E_NET(2)。
func classifyListenError(err error) (int, string) {
	// 低端口或无权限绑定时 Unix 返回 EACCES、Windows 可能返回 EPERM，均按权限不足处理
	if errors.Is(err, syscall.EACCES) || errors.Is(err, syscall.EPERM) {
		return 4, "E_PERM"
	}
	return 2, "E_NET"
}

// isAcceptOpError：判断错误是否为 Op=="accept" 的 *net.OpError；对应上游 acceptConnections 的退出条件。
// 上游用直接类型断言 err.(*net.OpError)，本卡用 errors.As 兼容包装错误，语义保持一致。
func isAcceptOpError(err error) bool {
	var opErr *net.OpError
	return errors.As(err, &opErr) && opErr.Op == "accept"
}

// startTCPListener：对照上游 StartTCPListener(bindIface, port, data)。
// 输入绑定地址、端口、待发送 stage2 字节与 accept 退出通知通道；成功返回 net.Listener，失败返回 err。
// 失败分支：绑定失败按 classifyListenError 记 ERROR 日志并返回 nil, err（不创建 Job）。
func startTCPListener(bindIface string, port uint16, data []byte, acceptDone chan struct{}) (net.Listener, error) {
	// 上游先记 "Starting Raw TCP listener on %s:%d"；JoinHostPort 兼容 IPv6 字面量
	addr := net.JoinHostPort(bindIface, strconv.Itoa(int(port)))
	logEvent("INFO", "listener.start", "", "", 0,
		fmt.Sprintf("Starting Raw TCP listener on %s:%d", bindIface, port), "", addr, -1, -1)
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		// 绑定失败分类记日志后返回：权限拒绝 4，其余网络/地址占用错误 2
		rc, short := classifyListenError(err)
		logEvent("ERROR", "listener.start", "", "", rc, "raw TCP listener bind failed", short+": "+err.Error(), addr, -1, -1)
		return nil, err
	}
	// 绑定成功后后台起 accept 循环，与上游 go acceptConnections(ln, data) 一致
	go acceptConnections(ln, data, acceptDone)
	return ln, nil
}

// acceptConnections：对照上游 acceptConnections(ln, data)；只退出于 Op=="accept" 的 *net.OpError。
// 输入监听器、stage2 字节与退出通知通道；无返回值，退出（含 panic 兜底）时关闭 acceptDone。
func acceptConnections(ln net.Listener, data []byte, acceptDone chan struct{}) {
	// 无论正常退出、错误退出还是 panic 兜底都关闭 acceptDone，供停止路径等待端口释放
	defer func() {
		if r := recover(); r != nil {
			logEvent("ERROR", "listener.accept_panic", "", "", 2, "recovered panic in accept loop",
				fmt.Sprintf("E_INTERNAL: %v", r), "", -1, -1)
		}
		if acceptDone != nil {
			close(acceptDone)
		}
	}()
	for {
		conn, err := ln.Accept()
		if err != nil {
			// 监听器被 Close 后 Accept 返回 Op=="accept" 的 *net.OpError，正常退出循环
			if isAcceptOpError(err) {
				logEvent("INFO", "listener.stop", "", "", 0, "accept loop exit after listener close", "", "", -1, -1)
				break
			}
			// 其他 accept 错误只记日志并继续，与上游 tcpLog.Errorf + continue 一致
			logEvent("ERROR", "listener.accept_failed", "", "", 2, "Accept failed", "E_NET: "+err.Error(), "", -1, -1)
			continue
		}
		// 每个连接独立 goroutine 写出同一份 data；不读取对端、不保留连接、无并发上限
		go handleConnection(conn, data)
	}
}

// handleConnection：对照上游 handleConnection(conn, data)；记日志后一次 Write，随后立即 Close。
// 输入已接受的连接与 stage2 字节；无返回值。上游忽略 Write/Close 错误，本卡把写失败记 WARN 但同样关闭。
func handleConnection(conn net.Conn, data []byte) {
	remote := conn.RemoteAddr().String()
	// 上游用 mtlsLog 记 Accepted incoming connection，本卡用结构化日志记录对端地址
	logEvent("INFO", "listener.accept", "", "", 0, "Accepted incoming connection: "+remote, "", remote, -1, -1)
	// 对应上游 tcpLog.Infof("Sending shellcode (%d)\n", len(data))，先记将要写出的字节数
	logEvent("INFO", "stage.write_begin", "", "", 0, fmt.Sprintf("Sending shellcode (%d)", len(data)), "", remote, len(data), -1)
	start := time.Now()
	// 上游只调用 conn.Write(data)；本卡保留一次写出，并把错误或短写记录下来供排查
	n, werr := conn.Write(data)
	if werr != nil {
		logEvent("WARN", "stage.write_failed", "", "", 2, "stage write failed before close", "E_NET: "+werr.Error(), remote, n, int(time.Since(start).Milliseconds()))
	} else if n != len(data) {
		logEvent("WARN", "stage.write_failed", "", "", 2, "short write before close",
			fmt.Sprintf("E_NET: wrote %d of %d bytes", n, len(data)), remote, n, int(time.Since(start).Milliseconds()))
	} else {
		logEvent("INFO", "stage.write", "", "", 0, "stage2 written; closing connection", "", remote, n, int(time.Since(start).Milliseconds()))
	}
	// 上游写完立即 conn.Close()，不等待对端确认、不读取请求、不做后续应用层交互
	if cerr := conn.Close(); cerr != nil {
		logEvent("DEBUG", "conn.close", "", "", 0, "connection close reported error", "E_NET: "+cerr.Error(), remote, -1, -1)
	}
}
```
条件：见卡头前提；`server` 模式需能在 `<STAGER_HOST>:<STAGER_PORT>` 绑定（默认回环 1234，无需特权）；每个成功连接都会触发一次 `Write` 与 `Close`；`acceptConnections` 只由 `startTCPListener` 在绑定成功后启动。
检测/噪声：监听器在回环端口产生 `listening` 状态与入站 TCP 连接；每条连接表现为服务端单向写出 `len(data)` 字节后立即 FIN（客户端未发送数据），连接建立与关闭可由抓包、防火墙/会话日志或 `ss`/`netstat` 观察；`listener.accept_failed` 仅在非关闭类 accept 错误时出现。

### 8. 监听器 Job 注册表与关闭路径

本段对照 `jobs.go` 的 `StartTCPStagerListenerJob` 实现进程内作业表与关闭路径：`jobRegistry` 模拟 `core.Jobs`，`nextJobID` 生成递增值，`startTCPStagerListenerJob` 先绑定监听、成功后才构造 `Name: "TCP"`/`Description: "Raw TCP listener (stager only)"`/`Protocol: "tcp"`/`Port`/`JobCtrl`/`ProfileName` 的 `labJob`，再起清理 goroutine 等待 `<-job.JobCtrl`；`stopJob` 向无缓冲 `JobCtrl` 发信号并带超时等待清理 goroutine 与 `acceptDone`，对应上游 `ln.Close()` → `core.Jobs.Remove(job)` → 发布 `JobStoppedEvent` 的顺序。

```go
// TCP分阶段载荷投递.go 第 8/13 段：监听器 Job 注册表与关闭路径
// jobRegistry：模拟 core.Jobs 的进程内作业表；锁保护并发访问，next 自增生成 Job ID。
type jobRegistry struct {
	mu   sync.Mutex
	jobs map[int64]*labJob
	next int64
}

// gJobs 是本进程唯一作业表；server 模式只创建一个 TCP stager Job，不落盘。
var gJobs = &jobRegistry{jobs: map[int64]*labJob{}}

// nextJobID：原子取递增作业号，模拟 core.NextJobID()；返回正整数，无失败分支。
func nextJobID() int64 {
	gJobs.mu.Lock()
	defer gJobs.mu.Unlock()
	gJobs.next++
	return gJobs.next
}

// add：把已构建 Job 加入作业表；ID 由 nextJobID 在加锁范围内递增，不存在同 ID 竞争。
func (r *jobRegistry) add(job *labJob) {
	r.mu.Lock()
	defer r.mu.Unlock()
	r.jobs[job.ID] = job
}

// remove：从作业表移除指定 ID；对应上游 core.Jobs.Remove(job)。
func (r *jobRegistry) remove(id int64) {
	r.mu.Lock()
	defer r.mu.Unlock()
	delete(r.jobs, id)
}

// count：返回当前作业数，供收尾日志核对；仅进程内状态，不写数据库。
func (r *jobRegistry) count() int {
	r.mu.Lock()
	defer r.mu.Unlock()
	return len(r.jobs)
}

// startTCPStagerListenerJob：对照上游 jobs.go 第 231-264 行。
// 输入 host/port/name/shellcode；成功返回含 ID/Name/Description/Protocol/Port/ProfileName/JobCtrl 的 job。
// 失败分支：绑定失败直接返回 err 且不创建 Job（上游注释 If we fail to bind don't setup the Job）。
func startTCPStagerListenerJob(host string, port uint16, name string, shellcode []byte) (*labJob, error) {
	// 先绑定监听并启动 accept 循环；acceptDone 用于实验停止路径等待循环退出
	acceptDone := make(chan struct{})
	ln, err := startTCPListener(host, port, shellcode, acceptDone)
	if err != nil {
		// 上游此处直接 return nil, err，不分配 Job、不写作业表
		return nil, err
	}
	// 按上游字段构造 Job：Name/Description/Protocol 固定，ProfileName 记录 name 参数
	job := &labJob{
		ID:          nextJobID(),
		Name:        "TCP",
		Description: "Raw TCP listener (stager only)",
		Protocol:    "tcp",
		Port:        port,
		JobCtrl:     make(chan bool),
		ProfileName: name,
		listener:    ln,
		acceptDone:  acceptDone,
		stopped:     make(chan struct{}),
	}
	// 清理 goroutine：阻塞等待 JobCtrl 信号（上游 <-job.JobCtrl），收到后关闭监听器、移除 Job、发布 JobStoppedEvent
	go func() {
		<-job.JobCtrl
		logEvent("INFO", "job.stop", "", "", 0, fmt.Sprintf("Stopping TCP listener (%d) ...", job.ID), "", "", -1, -1)
		// ln.Close() 使 accept 循环的 Accept 返回 *net.OpError{Op:"accept"} 并退出；已接受连接不在此关闭
		if cerr := ln.Close(); cerr != nil {
			logEvent("DEBUG", "job.stop", "", "", 0, "listener close reported error", "E_NET: "+cerr.Error(), "", -1, -1)
		}
		// 顺序对应上游：先 core.Jobs.Remove(job)，再 EventBroker.Publish(JobStoppedEvent)
		gJobs.remove(job.ID)
		logEvent("INFO", "job.removed", "", "", 0,
			fmt.Sprintf("Job %d removed; JobStoppedEvent published name=%s profile=%s port=%d", job.ID, job.Name, job.ProfileName, job.Port),
			"", "", -1, -1)
		// 关闭 stopped 通知 stopJob 等待者：清理 goroutine 已完成
		close(job.stopped)
	}()
	// 与上游一致：先创建清理 goroutine 再登记 Job，随后返回给调用方
	gJobs.add(job)
	logEvent("INFO", "job.added", "", "", 0,
		fmt.Sprintf("Job %d (%s) started: profile=%s port=%d description=%s", job.ID, strings.ToLower(job.Name), job.ProfileName, job.Port, job.Description),
		"", net.JoinHostPort(host, strconv.Itoa(int(port))), -1, -1)
	return job, nil
}

// stopJob：按上游关闭路径停止 Job：向 JobCtrl 发送信号，等待清理 goroutine 与 accept 循环退出。
// 输入待停止 Job 与单步等待上限 wait；成功返回 nil。
// 失败分支：发送、清理或 accept 退出超过 wait 返回 E_TIMEOUT(2)，调用方记 fatal 并退出。
func stopJob(job *labJob, wait time.Duration) error {
	if job == nil {
		return nil
	}
	// JobCtrl 为无缓冲通道；单独 goroutine 发送以便主线程带超时等待，避免卡死
	sent := make(chan struct{})
	go func() {
		job.JobCtrl <- true
		close(sent)
	}()
	select {
	case <-sent:
	case <-time.After(wait):
		return newErr(2, "E_TIMEOUT", "job control send timed out")
	}
	// 等待清理 goroutine 完成 Remove 与 JobStoppedEvent 发布
	select {
	case <-job.stopped:
	case <-time.After(wait):
		return newErr(2, "E_TIMEOUT", "job cleanup timed out")
	}
	// 实验补充：等待 accept 循环真正退出，确认端口已释放后再报告 server.stop
	if job.acceptDone != nil {
		select {
		case <-job.acceptDone:
		case <-time.After(wait):
			return newErr(2, "E_TIMEOUT", "accept loop did not exit after listener close")
		}
	}
	return nil
}
```
条件：见卡头前提；本段只在 `server` 模式被调用；`startTCPStagerListenerJob` 成功返回后 Job 已登记，`stopJob` 依赖清理 goroutine 消费 `JobCtrl`（无缓冲）并在关闭监听器后关闭 `stopped`；停止路径不主动关闭既有连接。
检测/噪声：`job.added`/`job.stop`/`job.removed` 为程序自产日志，对应上游 `jobs` 表的创建/停止与 `JobStoppedEvent`；`ln.Close()` 仅关闭监听套接字，不产生新的连接写出；作业表只在进程内存，不写 `sliver.db` 或 `audit.json`。

### 9. Stager 客户端：长度前缀与原始读取

本段实现 stager 侧读取与协议校验：`parseStageSize` 解析 4 字节小端长度并拒绝 0 或超过 16 MiB；`dialStager` 只连接配置中的回环地址并设 5 秒超时；`readPrefixedStage` 按 `Stagers.md` 的 meterpreter 协议先读 4 字节长度再按长度读满 stage2；`readRawStage` 在 `--raw` 下读到 EOF 并限制 16 MiB+1 防内存膨胀；`observePeerClose` 在带前缀模式下再读 1 字节，核对服务端写出后立即 FIN 且没有额外应用层数据。客户端只记录长度与 SHA-256 前缀，不执行载荷。

```go
// TCP分阶段载荷投递.go 第 9/13 段：Stager 客户端长度前缀与原始读取
// parseStageSize：解析 4 字节小端长度前缀；输入必须为 4 字节。
// 失败分支：长度非 4、值为 0 或超过 16 MiB 返回 E_FRAME(3)；成功返回 int 长度与 nil。
func parseStageSize(hdr []byte) (int, error) {
	if len(hdr) != 4 {
		return 0, newErr(3, "E_FRAME", "stage size header must be 4 bytes")
	}
	// meterpreter TCP stager 的 stage 2 大小前缀为小端 uint32
	size := binary.LittleEndian.Uint32(hdr)
	// 0 无法构成有效 stage2；超过 D02 <SHELLCODE_FILE> 上限 16 MiB 拒绝分配
	if size == 0 || size > maxStageFileBytes {
		return 0, newErr(3, "E_FRAME", fmt.Sprintf("declared stage size %d out of range", size))
	}
	return int(size), nil
}

// dialStager：只连接配置中的回环地址，设置 5 秒连接与读写截止时间。
// 输入合并配置；成功返回连接、远端 "host:port" 与 nil。
// 失败分支：连接超时返回 E_TIMEOUT(2)，其余连接错误返回 E_NET(2)，并记 client.connect_failed。
func dialStager(cfg *Config) (net.Conn, string, error) {
	addr := net.JoinHostPort(cfg.Host, strconv.Itoa(int(cfg.Port)))
	start := time.Now()
	conn, err := net.DialTimeout("tcp", addr, ioTimeout)
	if err != nil {
		// 区分超时与拒绝/重置：两者退出码均为 2，但短码不同
		rc, short := 2, "E_NET"
		var ne net.Error
		if errors.As(err, &ne) && ne.Timeout() {
			short = "E_TIMEOUT"
		}
		logEvent("ERROR", "client.connect_failed", "", "", rc, "connect to stager listener failed",
			short+": "+err.Error(), addr, -1, int(time.Since(start).Milliseconds()))
		return nil, addr, newErr(rc, short, err.Error())
	}
	// 连接建立后设 5 秒读写截止时间，避免服务端不发送/不关闭导致客户端挂死
	_ = conn.SetDeadline(time.Now().Add(ioTimeout))
	logEvent("INFO", "client.connect", "", "", 0, "connected to stager listener", "", addr, -1, int(time.Since(start).Milliseconds()))
	return conn, addr, nil
}

// readPrefixedStage：按 Stagers.md 的 meterpreter 协议：先读 4 字节小端长度，再按长度下载 stage2。
// 输入连接与远端地址；成功返回完整 stage2 字节切片。
// 失败分支：头读取失败/截断/长度非法 E_FRAME(3)/E_NET(2)；负载读不满归 E_NET(2)。
func readPrefixedStage(conn net.Conn, remote string) ([]byte, error) {
	hdr := make([]byte, 4)
	// 对端可能在写 4 字节前断开：io.EOF/ErrUnexpectedEOF 归 E_NET
	if _, err := io.ReadFull(conn, hdr); err != nil {
		logEvent("ERROR", "client.stage_header", "", "", 2, "failed to read 4-byte stage size",
			"E_NET: "+err.Error(), remote, 0, -1)
		return nil, newErr(2, "E_NET", err.Error())
	}
	// 解析并校验小端长度；0 或超过 16 MiB 按 E_FRAME 拒绝且不分配内存
	size, perr := parseStageSize(hdr)
	if perr != nil {
		logEvent("ERROR", "client.stage_header", "", "", 3, "invalid declared stage size",
			perr.Error(), remote, 0, -1)
		return nil, perr
	}
	logEvent("INFO", "client.stage_header", "", "", 0,
		fmt.Sprintf("stage2 size prefix: %d bytes (little-endian uint32)", size), "", remote, 4, -1)
	// 按声明长度分配并读满；读取中出现 EOF/短读归 E_NET
	buf := make([]byte, size)
	n, err := io.ReadFull(conn, buf)
	if err != nil {
		logEvent("ERROR", "client.stage_recv", "", "", 2,
			fmt.Sprintf("stage2 truncated: got %d of %d bytes", n, size), "E_NET: "+err.Error(), remote, n, -1)
		return nil, newErr(2, "E_NET", err.Error())
	}
	// 读满声明长度；是否还有额外字节由 observePeerClose 检查
	return buf, nil
}

// readRawStage：在 --raw 下读到 EOF，最多读 maxStageFileBytes+1 字节以判断超限。
// 输入连接与远端地址；成功返回非空且不超过 16 MiB 的字节切片。
// 失败分支：0 字节或超过 16 MiB 归 E_FRAME(3)，读错误归 E_NET(2)。
func readRawStage(conn net.Conn, remote string) ([]byte, error) {
	// 限制读取上限，防止对端持续发送导致内存增长；多读 1 字节用于判定超限
	limited := io.LimitReader(conn, maxStageFileBytes+1)
	var buf bytes.Buffer
	n, err := io.Copy(&buf, limited)
	if err != nil {
		logEvent("ERROR", "client.raw_recv", "", "", 2,
			fmt.Sprintf("raw stage read failed after %d bytes", n), "E_NET: "+err.Error(), remote, int(n), -1)
		return nil, newErr(2, "E_NET", err.Error())
	}
	// 0 字节说明对端未发送即关闭；--raw 模式无法区分合法空 stage，统一按 E_FRAME 拒绝
	if n == 0 {
		logEvent("ERROR", "client.raw_recv", "", "", 3, "peer closed without sending stage bytes",
			"E_FRAME: empty stage", remote, 0, -1)
		return nil, newErr(3, "E_FRAME", "empty stage")
	}
	// 读到上限 +1 表示对端发送超过 16 MiB，按 E_FRAME 拒绝
	if n > maxStageFileBytes {
		logEvent("ERROR", "client.raw_recv", "", "", 3, "raw stage exceeds 16 MiB",
			"E_FRAME: raw stage too large", remote, int(n), -1)
		return nil, newErr(3, "E_FRAME", "raw stage exceeds 16 MiB")
	}
	return buf.Bytes(), nil
}

// observePeerClose：在读满 stage2 后尝试再读 1 字节，核对服务端是否立即 FIN 且无后续应用层数据。
// 输入连接与远端地址；成功（EOF 或未观察到额外数据）返回 nil。
// 失败分支：读到额外字节返回 E_FRAME(3)；读超时只记 WARN 并返回 nil，不否定已读满的 stage2。
func observePeerClose(conn net.Conn, remote string) error {
	// 复核「写出后立即关闭」：读到 EOF 表示对端正常关闭；读到额外字节说明协议不符
	_ = conn.SetReadDeadline(time.Now().Add(2 * time.Second))
	var one [1]byte
	n, err := conn.Read(one[:])
	if n > 0 {
		logEvent("WARN", "client.stage_invalid", "", "", 3, "unexpected trailing bytes after stage2",
			"E_FRAME: trailing application data", remote, n, -1)
		return newErr(3, "E_FRAME", "trailing bytes after stage2")
	}
	if errors.Is(err, io.EOF) {
		logEvent("INFO", "client.fin_observed", "", "", 0, "server sent FIN immediately after stage2", "", remote, 0, -1)
		return nil
	}
	// 非 EOF（如半关闭延迟或读超时）只记 WARN，不改变已成功读取 stage2 的结论
	logEvent("WARN", "client.fin_observed", "", "", 0, "no immediate FIN observed after stage2",
		"E_TIMEOUT: "+err.Error(), remote, 0, -1)
	return nil
}
```
条件：见卡头前提；客户端只连接 `<STAGER_HOST>:<STAGER_PORT>`（配置阶段强制回环）；默认按 4 字节小端长度前缀读取，`--raw` 读到 EOF；单次操作截止时间 5 秒，FIN 复核另设 2 秒读截止。
检测/噪声：客户端主动发起一条到监听端口的 TCP 连接，读满后对端 FIN 可被本机抓包观察；`client.stage_invalid` 对应 stage2 后仍有数据的协议异常；客户端不写盘、不执行字节，仅内存保存并在日志中输出长度与 SHA-256 前 8 位。

### 10. 客户端运行编排

本段由 `runClient` 串联客户端流程：先记协议形态（默认 meterpreter 4 字节小端长度，`--raw` 为读到 EOF），`dialStager` 建连后按模式读取 stage2，只记录长度与 SHA-256 前 8 位；带前缀模式再调 `observePeerClose` 核对服务端立即 FIN。任何阶段失败按对应 `cardError` 退出码返回，成功返回 0。

```go
// TCP分阶段载荷投递.go 第 10/13 段：客户端运行编排
// runClient：客户端模式入口；连接回环监听、按配置读取 stage2 并核对立即 FIN。
// 输入合并配置；成功返回 0，失败返回 D02 退出码 2/3（连接/截断/长度/额外字节）。
func runClient(cfg *Config) int {
	// 协议名仅用于日志说明，不改变读取分支
	protoName := "meterpreter-4-byte-le"
	if cfg.Raw {
		protoName = "raw-eof"
	}
	logEvent("INFO", "client.begin", "", "", 0, fmt.Sprintf("stager client: protocol=%s", protoName), "", "", -1, -1)
	// 建连失败已由 dialStager 记 client.connect_failed，这里只把错误转为退出码
	conn, remote, err := dialStager(cfg)
	if err != nil {
		return exitCodeOf(err)
	}
	// 延迟关闭连接；关闭报错只记 DEBUG，不覆盖已完成的读取结果
	defer func() {
		if cerr := conn.Close(); cerr != nil {
			logEvent("DEBUG", "conn.close", "", "", 0, "client close reported error", "E_NET: "+cerr.Error(), remote, -1, -1)
		}
	}()
	var stage []byte
	if cfg.Raw {
		// --raw：无长度前缀，读到 EOF 并限制 16 MiB 上限
		stage, err = readRawStage(conn, remote)
	} else {
		// 默认：先读 4 字节小端长度，再按长度读满 stage2
		stage, err = readPrefixedStage(conn, remote)
	}
	if err != nil {
		return exitCodeOf(err)
	}
	// 只记录长度与摘要前 8 位，不把完整 stage2 字节写入日志
	sum := sha256.Sum256(stage)
	logEvent("INFO", "client.stage_done", "", "", 0,
		fmt.Sprintf("stage2 received: bytes=%d sha256_prefix=%s no_exec=1", len(stage), hex.EncodeToString(sum[:8])),
		"", remote, len(stage), -1)
	// 带长度前缀模式读满后复核服务端立即 FIN 且无额外字节；--raw 已读到 EOF 即隐含 FIN
	if !cfg.Raw {
		if terr := observePeerClose(conn, remote); terr != nil {
			return exitCodeOf(terr)
		}
	}
	return 0
}
```
条件：见卡头前提；`client` 模式需要先有一次 `server` 运行在 `<STAGER_HOST>:<STAGER_PORT>` 监听，且测试载荷已由 `gen` 生成；`--raw` 仅在客户端使用，不能与 `--prepend-size` 同一次运行混用。
检测/噪声：每次运行产生一条到回环监听端口的 TCP 连接；默认协议在服务端启用 `--prepend-size` 时正常完成并记 `client.fin_observed`；若服务端未加前缀，前 4 字节测试载荷被误读为长度，可能触发 `client.stage_header` 的 `E_FRAME` 或读满后超时/`E_NET`，可用于验证长度前缀的必要性。

### 11. 服务端运行编排与优雅停止

本段由 `runServer` 串联服务端流程：读 `<STAGER_SHELLCODE_FILE>` 并记录长度与摘要前缀，按 `--prepend-size` 准备发送字节，调用 `startTCPStagerListenerJob` 建监听与 Job（绑定失败按 `E_PERM`/`E_NET` 返回），记录 `server.ready` 后阻塞等待 SIGINT/SIGTERM；收到信号后调用 `stopJob` 走 `JobCtrl` → `ln.Close()` → accept 退出 → 移除 Job 的关闭路径。

```go
// TCP分阶段载荷投递.go 第 11/13 段：服务端运行编排与优雅停止
// runServer：服务端模式入口；加载测试 stage2、启动 TCP stager Job、等待停止信号并清理。
// 输入上下文与合并配置；成功停止返回 0，载荷/绑定/停止失败返回 1–4 的 D02 退出码。
func runServer(ctx context.Context, cfg *Config) int {
	// 1) 读取本机测试 stage2 文件（1 B–16 MiB），失败按 E_NOT_FOUND/E_PERM/E_ARG/E_INTERNAL 返回
	payload, err := loadShellcodeFile(cfg.ShellcodeFile)
	if err != nil {
		return reportFatal("payload.load_failed", err, "")
	}
	// 只记录长度与 SHA-256 前 8 位，不打印完整载荷
	sum := sha256.Sum256(payload)
	logEvent("INFO", "payload.loaded", "", "", 0,
		fmt.Sprintf("stage2 test payload loaded: bytes=%d sha256_prefix=%s path=%s",
			len(payload), hex.EncodeToString(sum[:8]), cfg.ShellcodeFile), "", "", len(payload), -1)
	// 2) 与上游 GenerateStage 侧一致：--prepend-size 时先加 4 字节小端长度前缀；监听器只写出最终字节
	stage := buildStageBytes(payload, cfg.PrependSize)
	logEvent("INFO", "stage.prepared", "", "", 0,
		fmt.Sprintf("stage ready: raw_bytes=%d wire_bytes=%d prepend_size=%t", len(payload), len(stage), cfg.PrependSize),
		"", "", len(stage), -1)
	// 3) 启动监听 Job：绑定失败时不创建 Job，由 classifyListenError 区分 E_PERM/E_NET
	job, err := startTCPStagerListenerJob(cfg.Host, cfg.Port, cfg.Name, stage)
	if err != nil {
		rc, short := classifyListenError(err)
		logEvent("ERROR", "fatal", "", "", rc, "TCP stager listener bind failed",
			short+": "+err.Error(), net.JoinHostPort(cfg.Host, strconv.Itoa(int(cfg.Port))), -1, -1)
		return rc
	}
	// 4) 输出 job 元数据摘要，便于与上游 jobs 表（ID/Name/Protocol/Port）对照
	addr := net.JoinHostPort(cfg.Host, strconv.Itoa(int(cfg.Port)))
	logEvent("INFO", "server.ready", "", "", 0,
		fmt.Sprintf("job %d ready: name=%s protocol=%s port=%d profile=%s description=%s (no session/task loop)",
			job.ID, job.Name, job.Protocol, job.Port, job.ProfileName, job.Description), "", addr, -1, -1)
	// 5) 阻塞等待 Ctrl+C/SIGTERM；期间每次入站连接由 handleConnection 写出一份 stage 后立即关闭
	<-ctx.Done()
	logEvent("INFO", "server.stop_requested", "", "", 0, "shutdown signal received; stopping TCP stager job", "", "", -1, -1)
	// 6) 走与上游相同的关闭路径：JobCtrl 信号 -> ln.Close() -> accept 以 Op=="accept" 退出 -> 移除 Job
	if serr := stopJob(job, 5*time.Second); serr != nil {
		return reportFatal("job.stop_failed", serr, "")
	}
	logEvent("INFO", "server.stop", "", "", 0,
		fmt.Sprintf("TCP stager listener stopped cleanly; jobs_remaining=%d", gJobs.count()), "", "", -1, -1)
	return 0
}
```
条件：见卡头前提；`server` 模式需要 `<STAGER_SHELLCODE_FILE>` 存在（缺失退出 1）且 `<STAGER_HOST>:<STAGER_PORT>` 可绑定；等待信号期间可接受任意数量连接，每个连接独立写出同一份 `stage`；停止等待每一步最多 5 秒，超时按 `E_TIMEOUT` 退出 2。
检测/噪声：`server` 启动后在回环端口出现监听套接字与 `job.added`/`server.ready` 日志；每个连接产生 `listener.accept`、`stage.write_begin`、`stage.write` 与对端立即 FIN；收到信号后出现 `job.stop`、`listener.stop`、`job.removed`、`server.stop`；不写数据库与审计文件。

### 12. 测试载荷生成与只读自检

本段实现两个辅助模式：`runGen` 用 `buildTestPayload` 生成确定性非可执行测试字节并写入 `<STAGER_SHELLCODE_FILE>`；`runSelftest` 只做纯内存检查，验证测试载荷确定性、4 字节长度前缀布局、`parseStageSize` 对 0 与超过 16 MiB 的拒绝、`isAcceptOpError`/`classifyListenError` 的分类、回环/名称/路径辅助以及 D02 级别与退出码映射，不监听、不联网、不写文件。

```go
// TCP分阶段载荷投递.go 第 12/13 段：测试载荷生成与只读自检
// runGen：生成确定性测试字节并写入 <STAGER_SHELLCODE_FILE>；返回 D02 退出码 0 或失败码。
func runGen(cfg *Config) int {
	// 测试载荷只含固定标记与伪随机填充，不是可执行 shellcode，也不加载或运行
	payload := buildTestPayload(cfg.TestPayloadSize)
	if err := writeTestPayload(cfg.ShellcodeFile, payload); err != nil {
		return reportFatal("payload.generate_failed", err, "")
	}
	// 记录写入字节数与 SHA-256 前 8 位，便于与 server 的 payload.loaded 对照
	sum := sha256.Sum256(payload)
	logEvent("INFO", "payload.generated", "", "", 0,
		fmt.Sprintf("test stage2 written: bytes=%d sha256_prefix=%s path=%s non_executable=1",
			len(payload), hex.EncodeToString(sum[:8]), cfg.ShellcodeFile), "", "", len(payload), -1)
	return 0
}

// runSelftest：只读自检；验证载荷确定性、4 字节前缀布局、长度解析、错误分类与回环/名称/路径规则。
// 输入合并配置；不监听、不联网、不写文件；全部通过返回 0，任一检查失败记 ERROR 并返回 3。
func runSelftest(cfg *Config) int {
	logEvent("INFO", "selftest.begin", "", "", 0, "read-only selftest: no listener, no network, no file writes", "", "", -1, -1)
	// fail 统一记录失败事件并返回 E_VERIFY 分类的退出码 3
	fail := func(what, detail string) int {
		logEvent("ERROR", "selftest.failed", "", "", 3, "selftest check failed: "+what, "E_VERIFY: "+detail, "", -1, -1)
		return 3
	}
	// 1) 测试载荷具有固定标记且同尺寸可重复生成，确保传输练习结果可复现
	payload := buildTestPayload(minTestPayload)
	if len(payload) != minTestPayload || !bytes.HasPrefix(payload, []byte("CSKF-LAB-STAGE2-TEST-ONLY")) ||
		!bytes.Equal(payload, buildTestPayload(minTestPayload)) {
		return fail("test payload determinism", "marker or length mismatch")
	}
	// 2) 长度前缀布局：4 字节小端长度 + 原字节；未开启时 buildStageBytes 原样返回
	prefixed := buildStageBytes(payload, true)
	if len(prefixed) != len(payload)+4 || binary.LittleEndian.Uint32(prefixed[:4]) != uint32(len(payload)) ||
		!bytes.Equal(prefixed[4:], payload) {
		return fail("prepend size layout", "prefix length or payload mismatch")
	}
	if !bytes.Equal(buildStageBytes(payload, false), payload) {
		return fail("raw stage passthrough", "buildStageBytes changed payload with prepend=false")
	}
	// 3) parseStageSize 接受合法长度，拒绝 0 与 maxStageFileBytes+1；错误必须归 E_FRAME(3)
	if n, err := parseStageSize(prefixed[:4]); err != nil || n != len(payload) {
		return fail("parse valid stage size", "valid header rejected")
	}
	if _, err := parseStageSize([]byte{0, 0, 0, 0}); err == nil {
		return fail("parse zero stage size", "zero length accepted")
	}
	tooBig := make([]byte, 4)
	binary.LittleEndian.PutUint32(tooBig, uint32(maxStageFileBytes+1))
	if _, err := parseStageSize(tooBig); err == nil {
		return fail("parse oversized stage size", "size above 16 MiB accepted")
	}
	// 4) Accept 退出条件与监听错误分类：Op=="accept" 才退出；EACCES 归 E_PERM，其余归 E_NET
	if !isAcceptOpError(&net.OpError{Op: "accept", Net: "tcp"}) ||
		isAcceptOpError(&net.OpError{Op: "read", Net: "tcp"}) {
		return fail("accept error classification", "Op accept predicate incorrect")
	}
	if rc, short := classifyListenError(syscall.EACCES); rc != 4 || short != "E_PERM" {
		return fail("listen error classification", "EACCES not mapped to E_PERM")
	}
	if rc, short := classifyListenError(errors.New("bind failed")); rc != 2 || short != "E_NET" {
		return fail("listen error classification", "generic listen error not mapped to E_NET")
	}
	// 5) 回环/名称/路径与枚举辅助是纯函数，验证关键拒绝条件
	if !isLoopbackHost("127.0.0.1") || isLoopbackHost("0.0.0.0") || !validStagerName("cskf-lab") ||
		validStagerName("bad name") || !validLabPath("ok.bin") || validLabPath("../x") {
		return fail("config validation helpers", "loopback/name/path predicate incorrect")
	}
	if levelOf("INFO") != 1 || levelOf("BOGUS") != -1 || exitOf("E_FRAME") != 3 || exitOf("E_PERM") != 4 {
		return fail("level and exit mapping", "D02 mapping mismatch")
	}
	// 所有检查通过：打印只读摘要并记 selftest.ok
	summary := fmt.Sprintf("selftest ok: host=%s port=%d name=%s shellcode=%s mode=%s prepend_size=%t log_level=%s no_listen=1 no_network=1 no_file_write=1",
		cfg.Host, cfg.Port, cfg.Name, cfg.ShellcodeFile, cfg.Mode, cfg.PrependSize, cfg.LogLevel)
	logEvent("INFO", "selftest.ok", "", "", 0, summary, "", "", -1, -1)
	fmt.Println(summary)
	return 0
}
```
条件：见卡头前提；`gen` 只写 `<STAGER_SHELLCODE_FILE>`（创建父目录，权限 0600）；`selftest` 不绑定端口、不连接网络、不创建或读取 stage2 文件，所有检查均在内存完成。
检测/噪声：`gen` 产生一次测试载荷文件创建/写入（可被 Sysmon 11 或文件审计看到），属准备噪声；`selftest` 只写 `stderr` 日志与 `stdout` 摘要，不产生监听、连接或文件写入。

### 13. 致命错误映射与程序入口

本段实现 `reportFatal` 与 `main`：`reportFatal` 把 `cardError` 或普通错误写成 `fatal` 日志并返回 D02 退出码；`main` 先合并配置并设置日志级别，再按 `mode` 分派 `selftest`/`gen`/`client`/`server`，`server` 模式用 `signal.NotifyContext` 监听 Ctrl+C 与 SIGTERM 以触发优雅停止。

```go
// TCP分阶段载荷投递.go 第 13/13 段：致命错误映射与程序入口
// reportFatal：把受控或普通错误写成 fatal 日志并返回 D02 退出码；输入事件名、错误与 remote。
// 失败分支：cardError 保留 code/short/detail，其他错误归 E_INTERNAL(2)；无额外返回值。
func reportFatal(event string, err error, remote string) int {
	rc, short, detail := 2, "E_INTERNAL", err.Error()
	// cardError 携带明确的 code/short/detail；其他错误保持 E_INTERNAL(2) 兜底
	var ce *cardError
	if errors.As(err, &ce) {
		rc, short, detail = ce.code, ce.short, ce.detail
	}
	logEvent("ERROR", "fatal", "", "", rc, event, short+": "+detail, remote, -1, -1)
	return rc
}

// main：程序入口；合并配置、设置日志级别、按 mode 分派 selftest/gen/client/server 并返回退出码。
// 失败分支：配置错误直接写 fatal 并按 cardError 退出；各模式返回值 0–4 直接作为进程退出码。
func main() {
	cfg, err := resolveConfig(os.Args[1:])
	if err != nil {
		// 配置阶段失败时日志级别尚未生效，logEvent 使用默认阈值写 fatal 并按 cardError 退出
		rc, short, detail := 1, "E_ARG", err.Error()
		var ce *cardError
		if errors.As(err, &ce) {
			rc, short, detail = ce.code, ce.short, ce.detail
		}
		logEvent("ERROR", "fatal", "", "", rc, "configuration rejected", short+": "+detail, "", -1, -1)
		os.Exit(rc)
	}
	// 配置通过后才更新日志阈值，避免非法 log_level 影响错误输出
	if lv := levelOf(cfg.LogLevel); lv >= 0 {
		gLogLevel = lv
	}
	logEvent("INFO", "config.loaded", "", "", 0,
		fmt.Sprintf("config loaded: host=%s port=%d name=%s shellcode=%s mode=%s prepend_size=%t raw=%t log_level=%s",
			cfg.Host, cfg.Port, cfg.Name, cfg.ShellcodeFile, cfg.Mode, cfg.PrependSize, cfg.Raw, cfg.LogLevel), "", "", -1, -1)
	// 按模式分派；每种模式返回 D02 退出码 0–4
	switch cfg.Mode {
	case "selftest":
		os.Exit(runSelftest(cfg))
	case "gen":
		os.Exit(runGen(cfg))
	case "client":
		os.Exit(runClient(cfg))
	case "server":
		// 监听 Ctrl+C/SIGTERM，取消后关闭监听器并退出 0
		ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
		code := runServer(ctx, cfg)
		stop()
		os.Exit(code)
	default:
		// resolveConfig 已拒绝未知模式，这里防御性返回 E_ARG
		logEvent("ERROR", "fatal", "", "", 1, "unknown mode", "E_ARG: "+cfg.Mode, "", -1, -1)
		os.Exit(1)
	}
}
```
条件：见卡头前提；`main` 只在 `server` 模式注册信号上下文；`--help` 在 `parseArgs` 阶段直接退出 0，不写日志；所有受控错误均通过 `cardError` 的 code 映射到 D02 第 5.1 节退出码。
检测/噪声：`fatal` 日志按实际失败类输出 `rc` 与短码；`server` 收到信号后产生 `server.stop_requested`/`server.stop`；`fatal` 不含载荷字节、令牌或配置文件内容。

## 预期行为与失败分支

正常链路：在隔离靶场临时目录执行 `TCP分阶段载荷投递 --mode gen --config cskf.json` 生成 4096 字节确定性测试载荷 `./payload/stage2-test.bin`；再执行 `TCP分阶段载荷投递 --mode server --prepend-size --config cskf.json`，程序读取测试载荷并前置 4 字节小端长度（发送总长 4100 字节），在 `127.0.0.1:1234` 绑定监听并登记 Job 1（`Name: "TCP"`、`Description: "Raw TCP listener (stager only)"`、`Protocol: "tcp"`、`Port: 1234`、`ProfileName: "cskf-lab-tcp-stager"`）。另开终端执行 `TCP分阶段载荷投递 --mode client --config cskf.json`：客户端连到回环端口，先读 4 字节小端长度 `4096`，再读满 stage2，记录 `bytes=4096` 与 SHA-256 前 8 位，随后再读 1 字节观察到对端 FIN 并记 `client.fin_observed`，退出 0。对监听端口连续发起多次连接，每次都收到同一份 4100 字节并在写完后立即收到 FIN；服务端在此期间不读取对端任何字节，不建立会话或任务。`--prepend-size` 未开启时服务端原样发送 4096 字节，客户端 `--raw` 读到 EOF 同样收满；不带 `--raw` 的客户端会把测试载荷前 4 字节当长度，可能触发 `E_FRAME` 或等待截断（`E_NET`）。收到 Ctrl+C/SIGTERM 后服务端向 `JobCtrl` 发信号，关闭监听器、退出 accept 循环、移除 Job 并退出 0。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不合并配置、不读载荷 | 0 | `E_OK` |
| `--selftest` | 只读校验载荷确定性、前缀布局、长度解析、错误分类与配置辅助，`stdout` 输出 `selftest ok: ... no_listen=1 no_network=1 no_file_write=1` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--mode gen` | 生成本机测试字节并写 `<STAGER_SHELLCODE_FILE>`（必要时建父目录 0700，文件 0600） | 0 | `E_OK`（`payload.generated`） |
| 正常服务端 + 客户端（带 `--prepend-size`） | 服务端 `stage.prepared`（`wire_bytes=raw_bytes+4`）、`job.added`、`server.ready`；客户端 `client.stage_header`/`client.stage_done`/`client.fin_observed` | 0 | `E_OK`（`stage.write`/`server.stop` 等） |
| 服务端未开 `--prepend-size`，客户端默认按长度前缀读取 | 前 4 字节测试载荷被当长度：若为 0 或超 16 MiB 立即拒绝；否则按错误长度读满失败或读到额外字节 | 2 或 3 | `E_FRAME` / `E_NET`（`client.stage_header`/`client.stage_recv`/`client.stage_invalid`） |
| 服务端开 `--prepend-size`，客户端加 `--raw` | 客户端读到 EOF，得到 4 字节前缀加完整载荷（长度比原始载荷多 4）并记 `client.stage_done`；不记 `client.fin_observed` | 0 | `E_OK` |
| `<STAGER_SHELLCODE_FILE>` 不存在 | `server` 模式读取失败，提示先运行 `--mode gen`，不绑定端口 | 1 | `E_NOT_FOUND`（`fatal`） |
| `<STAGER_SHELLCODE_FILE>` 为空或超 16 MiB | 文件尺寸校验失败，不读入发送流程 | 1 | `E_ARG`（`fatal`） |
| 监听绑定失败：低端口被拒（EACCES/EPERM） | 记 `listener.start` ERROR，不创建 Job，直接退出 | 4 | `E_PERM`（`fatal`） |
| 监听绑定失败：端口占用或其他网络错误 | 记 `listener.start` ERROR，不创建 Job，直接退出 | 2 | `E_NET`（`fatal`） |
| `accept` 遇到 `*net.OpError` 且 `Op == "accept"` | 认为监听器已关闭，记 `listener.stop` 并退出循环，继续清理 Job | 0（正常停止） | `E_OK`（`listener.stop`） |
| `accept` 遇到其他错误 | 记 `listener.accept_failed`（`E_NET`）并继续循环，不创建 Job 回退 | 进程继续 | `E_NET`（`listener.accept_failed`） |
| `conn.Write(data)` 出错或短写 | 上游忽略错误；本卡记 WARN `stage.write_failed`（`E_NET`），仍立即 `conn.Close()` | 进程继续 | `E_NET`（`stage.write_failed`） |
| 客户端连接被拒/重置/中途断开 | `dialStager`/`readPrefixedStage`/`readRawStage` 记 ERROR，返回 2 | 2 | `E_NET`（`client.connect_failed`/`client.stage_recv`/`client.raw_recv`） |
| 客户端等待超时（连接、头或负载） | `net.Error.Timeout()` 或读截止超时，按超时返回 | 2 | `E_TIMEOUT`（`client.connect_failed` 等） |
| 长度前缀为 0 或超过 16 MiB | `parseStageSize` 返回 `E_FRAME`，不分配负载缓冲 | 3 | `E_FRAME`（`client.stage_header`） |
| 读满 stage2 后又收到额外字节 | `observePeerClose` 读到额外字节，按协议不符拒绝 | 3 | `E_FRAME`（`client.stage_invalid`） |
| `--raw` 收到 0 字节或超过 16 MiB | `readRawStage` 按 `E_FRAME` 拒绝 | 3 | `E_FRAME`（`client.raw_recv`） |
| 服务端收到 SIGINT/SIGTERM | `JobCtrl` 信号 → `ln.Close()` → accept 以 `Op == "accept"` 退出 → 移除 Job 并记 `server.stop` | 0（正常） | `E_OK`（`job.stop`/`job.removed`/`server.stop`） |
| `JobCtrl` 发送、清理或 accept 退出超过 5 秒 | `stopJob` 返回 `E_TIMEOUT`，记 `fatal` 退出 2 | 2 | `E_TIMEOUT`（`job.stop_failed`） |
| 未知参数、缺值、端口/`--gen-size` 越界、非回环主机、非法名称/路径、模式或选项冲突 | 配置阶段拒绝，不读载荷、不监听 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在 | 不继续合并，直接退出 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符或数值解析失败 | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件读取/stat 被拒，或 `gen`/`server` 文件读写、建目录被拒 | 按权限拒绝退出 4 | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

以下观测点按清单行要求、库内 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md) 第 1–3、8 节、[源码对照与部署](源码对照与部署.md) 第 8 节、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [Sysmon 日志采集 README](../../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做静态撰写与文档核对，未编译、未运行、未抓包或在实机采集事件，字段细节、规则名与阈值未确认处标「写卡时回填」。

- **入站短连接、单向写出固定长度二进制后立即 FIN（网络侧主判据）**：服务端不等待或读取客户端请求数据，而是接受连接后直接写出 `len(data)` 字节并 `conn.Close()`。抓包可见：客户端 SYN → 服务端 SYN-ACK → 客户端 ACK 后没有应用层请求（或客户端尚未发数据），服务端立即发出一个或多个 TCP 段携带 stage2 字节，随后服务端 FIN；总响应字节数等于测试载荷长度（未加前缀）或长度加 4（`--prepend-size`），同端口连续多次连接每次收到的字节完全相同、长度一致。若开启 `--prepend-size`，响应前 4 字节按小端解释应等于剩余字节数，这是区分 meterpreter 风格 stager 与普通文件下载的强特征。误报面：一次性文件下载、健康检查、TFTP、简单回显或配置分发也可能短连接单向响应，需结合端口、服务端进程、连接的周期性、后续 C2 会话或主机侧告警综合判断。规则名与阈值**写卡时回填**。
- **无 TLS/HTTP/应用层握手与协议特征**：TCP stager 是明文原始 TCP（`net.Listen("tcp", ...)` 后直接 `Write`），无 TLS ClientHello/ServerHello、无 HTTP 请求行与响应头、无 protobuf/长度帧协议头（除非预先启用 `--prepend-size` 的 4 字节前缀），也无应用层响应码。Suricata/Zeek 只能看到 TCP 会话与字节数；Zeek `conn.log` 典型表现为连接持续时间短、`orig_bytes` 很小或为 0、`resp_bytes` 等于 stage 大小、`history` 体现服务端先发数据与 FIN。不能仅凭“无协议解析结果”定性，应把端口、方向、字节数与重复性一起看；成品规则与阈值**写卡时回填**。
- **服务端应用日志与作业证据**：真实 Sliver 的 `tcpLog`/`mtlsLog` 写入服务端运行日志（`SLIVER_ROOT_DIR` 下的 `logs/sliver.log`/`sliver.json`，默认 `~/.sliver`），可检索 `Starting Raw TCP listener on <host>:<port>`、`Accepted incoming connection: <addr>`、`Sending shellcode (<N>)`、`Accept failed:` 与 `Stopping TCP listener (<ID>) ...`；控制台 `jobs` 中该 Job 的 `Protocol` 为 `tcp`、`Description` 为 `Raw TCP listener (stager only)`，RPC `StartTCPStagerListener` 还会把 `ListenerJob{Type: stage-listener, TCPConf: req}` 写入 `sliver.db`。`audit.json` 只记录新会话与新 beacon 两类 Warn 事件，**仅发生 stager 投递或 stage2 尚未回连时不会出现新会话审计行**；必须与随后 `ActiveC2` 会话或进程证据关联，不能把 `audit.json` 无记录误判为无投递。本卡实验程序对应日志为 `stderr` JSON Lines 的 `listener.start`/`listener.accept`/`stage.write`/`listener.stop`/`job.*` 事件，属实验自产记录，不等同真实 Sliver 数据。
- **主机侧（若 stager/植入体落端）**：在隔离 Windows 靶场启用 Sysmon 时，可关注 Sysmon 1（`ProcessCreate`：加载器 `Image`、`CommandLine`、`ParentImage`、`Hashes`）、Sysmon 3（`NetworkConnect`：`Image`、`DestinationIp`、`DestinationPort`，默认配置可能按端口/进程过滤，缺失不能证明无连接）、Sysmon 11（`FileCreate`：若 stager 先落盘 stage2 到临时目录）；安全日志 4688 与 Windows 防火墙允许/阻止日志记录出站连接到 `<STAGER_HOST>:<STAGER_PORT>` 的进程与时间；Linux 侧对应 `conntrack`/`iptables -j LOG`、`ss`/`netstat`、eBPF 连接跟踪与进程审计。Sysmon 22（DnsQuery）只在客户端用主机名而非 IP 连接时出现。**本卡不执行 stage2**，不采集执行后内存/线程事件；相关 EDR 内存扫描与 shellcode 执行观测超出本卡范围。字段与配置见 [Sysmon 日志采集 README](../../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../../../检测响应/Windows日志分析/README.md)。
- **防火墙、会话与流量日志关联**：边界/主机防火墙可记录首包方向、目标端口与允许/拒绝决策；NetFlow/IPFIX 或 Zeek 会话日志可看“服务端→客户端单边大字节数 + 短连接 + 同端口重复”；Windows 防火墙事件与 `Get-NetTCPConnection` 可核对监听端口。与常规 C2 长连接不同，本传输不会产生周期性轮询、心跳或双向应用层交互；stager 连接结束后，若 stage2 回调其他端口/协议（如 mTLS/HTTP/DNS），应另按对应通道卡观测并把两段连接按时间与对端地址串联。规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1105`（Ingress Tool Transfer，<https://attack.mitre.org/techniques/T1105/>，2026-12-22 核对）对应通过 TCP 连接从服务器下载 stage2 载荷；`T1095`（Non-Application Layer Protocol，<https://attack.mitre.org/techniques/T1095/>，2026-12-22 核对）对应原始 TCP 字节流、不使用标准应用层协议的传输形态（与 HTTP/HTTPS stager 区分）。库内衔接材料为 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；库内针对 Sliver TCP stager 的成品检测规则名与精确阈值**写卡时回填**。

## 清理与回滚

- 停止服务端：前台按 Ctrl+C 或发送 SIGTERM，等待 `server.stop` 后退出；确认无残留监听：`netstat -ano | findstr ":1234"` 或 PowerShell `Get-NetTCPConnection -LocalPort 1234 -State Listen -ErrorAction SilentlyContinue`（Linux 用 `ss -ltnp | grep ':1234'`）；如进程未响应信号，仅结束本卡自建的实验进程，不触碰其他服务。
- 删除实验产物：编译生成的 `TCP分阶段载荷投递`（Windows 加 `.exe`）、测试载荷 `<STAGER_SHELLCODE_FILE>`（默认 `./payload/stage2-test.bin`）及本卡新建的空 `payload/` 目录、临时 `cskf.json`、重定向的 `stderr` JSON Lines 文件与任何抓包/取证文件；核对仓库内只保留本卡 Markdown，无二进制、日志或配置残留。
- 清理环境变量：PowerShell `Remove-Item Env:CSKF_CONFIG,Env:CSKF_STAGER_HOST,Env:CSKF_STAGER_PORT,Env:CSKF_STAGER_NAME,Env:CSKF_STAGER_SHELLCODE_FILE,Env:CSKF_MODE,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`；Bash `unset CSKF_CONFIG CSKF_STAGER_HOST CSKF_STAGER_PORT CSKF_STAGER_NAME CSKF_STAGER_SHELLCODE_FILE CSKF_MODE CSKF_LOG_LEVEL`；新开会话核对 `Get-ChildItem Env:CSKF_*` 为空。
- 若按隔离部署步骤启动过真实 Sliver 服务端（本卡未执行）：先在控制台停止实验 job（`jobs` 查 ID 后用对应停止命令），再退出服务端；只清理本卡创建的 `<SLIVER_ROOT>`/`<OUT_DIR>` 与测试 profile/构建记录，**不要删除真实 `~/.sliver` 或生产数据目录**；若曾生成真实 shellcode 或植入体，在一次性虚拟机中回滚快照，不把样本、日志与抓包留在工作主机。
- 若为观测临时添加了防火墙规则、审计策略、Sysmon 配置或抓包工具：删除自建规则并恢复备份配置，停止自建采集会话，删除采集副本；核对防火墙规则与事件采集配置与测试前一致。本卡程序本身不写注册表、服务、计划任务或证书存储，无需额外系统回滚。
- 复验：确认端口不再监听、测试载荷文件与编译产物已删除、环境变量无残留、仓库 `git status` 仅包含目标卡片改动；如做过抓包，核对 `pcap` 中 loopback 流量仅来自本卡实验进程。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：卡头 7 字段、代码卡分段、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 日志、退出码 0–4 与短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-77 需求行与完成标准（本次只写目标卡，未修改清单与 README）。
- [控制通道与远程任务代码卡 README](../README.md)；[源码对照与部署](源码对照与部署.md)：Sliver 固定提交、入口对照、TCP stager 说明与本地隔离部署；[mTLS 会话与证书](mTLS会话与证书.md)：同目录 D02 格式与检测观测写法参考。
- 上游源码摘录（均属 BishopFox/sliver 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0，库内取得 2026-12-20）：[server/c2/tcp-stager.go](../../Sliver/server/c2/tcp-stager.go)、[server/c2/jobs.go](../../Sliver/server/c2/jobs.go)、[server/rpc/rpc-stager.go](../../Sliver源码架构/上游原文/sliver/server/rpc/rpc-stager.go)、[server/rpc/rpc-generate.go](../../Sliver源码架构/上游原文/sliver/server/rpc/rpc-generate.go)、[server/configs/server.go](../../Sliver/server/configs/server.go)、[上游原文 README](../../Sliver源码架构/上游原文/README.md)。
- 官方文档与专题：[Stagers.md](../../Sliver/docs/sliver-docs/pages/docs/md/Stagers.md)、[Getting Started.md](../../Sliver/docs/sliver-docs/pages/docs/md/Getting%20Started.md)、[Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)、[机制与源码拆解](../../Sliver源码架构/机制与源码拆解.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。
- 检测与日志观测：[Sysmon 日志采集 README](../../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../../检测响应/Sigma规则/README.md)、[Suricata 流量检测 README](../../../../../检测响应/Suricata流量检测/README.md)。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| Go Documentation：net | <https://pkg.go.dev/net> | `Listen`、`Listener`、`OpError`、`DialTimeout`、`JoinHostPort`；`Accept` 在监听器关闭后返回 `*net.OpError` |
| Go Documentation：io | <https://pkg.go.dev/io> | `ReadFull`、`LimitReader`、`Copy`；截断读取与上限控制 |
| RFC 9293（TCP） | <https://www.rfc-editor.org/rfc/rfc9293> | *Transmission Control Protocol (TCP)*，STD 7，2022-08；FIN 与连接关闭语义 |
| RFC 8259（JSON） | <https://www.rfc-editor.org/rfc/rfc8259> | *The JavaScript Object Notation (JSON) Data Interchange Format*，STD 90，2017-12 |
| Go Downloads | <https://go.dev/dl/> | 核对时稳定版 go1.27.5、go1.26.12（2026-12-08）；本卡程序基线 Go 1.21+ |
| MITRE ATT&CK：T1105、T1095 | <https://attack.mitre.org/techniques/T1105/> ；<https://attack.mitre.org/techniques/T1095/> | Ingress Tool Transfer；Non-Application Layer Protocol（2026-12-22 核对） |
| BishopFox/sliver（GPL-3.0） | <https://github.com/BishopFox/sliver> | 固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（库内归档），未复制其源码为可编译实现 |

### 许可

本卡正文与 Go 源码（`TCP分阶段载荷投递.go`）为项目补写原创内容，采用 MIT 许可，取得日期 2026-12-22。Sliver 源码与文档归 BishopFox 及贡献者所有，采用 GPL-3.0（`GPL-3.0-or-later`），本卡仅作静态引用、短片段说明与行号对照，未复制其源码作为可编译实现，原文与摘录保留原许可与出处；Go 标准库、RFC 归各自发布方所有，MITRE ATT&CK 编号与名称归 The MITRE Corporation，仅作出处标注。文中 `127.0.0.1`、`1234`、`cskf-lab-tcp-stager`、`./payload/stage2-test.bin`、时间戳、摘要与日志字段均为隔离靶场虚构或占位值；不含真实域名、公网 IP、真实凭据、令牌、密钥与真实恶意载荷。取得日期：2026-12-22。








