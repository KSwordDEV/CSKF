# gRPC 双向流 C2 骨架（R-C2X-59）
语言/运行时：Go 1.21+（单文件 `--role server|client`） ｜ 平台与架构：Linux/Windows x64（本地回环或授权隔离靶场） ｜ 依赖与版本：grpc-go v1.6x、protobuf v1.3x（`google.golang.org/protobuf/encoding/protowire`）、protoc + protoc-gen-go + protoc-gen-go-grpc（生成官方桩时） ｜ 前提与权限：仅本地隔离部署；`<C2_HOST>:<C2_PORT>` 可达；TLS 模式使用自建测试 CA 与测试证书并将 `<TLS_CA>` 导入客户端，h2c 模式仅限内网靶场；普通用户权限绑定该端口 ｜ 动作：`protoc --go_out=. --go-grpc_out=.` 生成 `c2.proto` 桩 → 服务端 `grpc.NewServer(grpc.Creds(credentials.NewTLS(cfg)))` 注册 `Session(stream)`，单 goroutine `stream.Recv()` 收帧、结果送发送队列、单 goroutine `stream.Send()` 下发 → 客户端 `grpc.NewClient(addr, WithTransportCredentials, WithKeepaliveParams(Time: <HEARTBEAT_S>, Timeout: 10s, PermitWithoutStream: true))` → `Session(ctx)` → 读写各一 goroutine；`type=PING` 每 `<HEARTBEAT_S>` 秒、PONG 回执；`io.EOF`、`codes.Unavailable(14)`、`DeadlineExceeded(4)` → 指数退避（上限 `<MAX_BACKOFF_S>`）重连 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<C2_HOST>`、`<C2_PORT>`、`<HEARTBEAT_S>`、`<MAX_BACKOFF_S>`、`<MAX_FRAME>`、`<TLS_CERT>`、`<TLS_KEY>`、`<TLS_CA>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出基于 HTTP/2 的 gRPC 双向流传输骨架，帮助防守方与学习者在隔离靶场复现固定服务路径的常连接行为，并对照代理、Zeek、Sysmon 日志核对检测观测点。文件保存为 `gRPC双向流骨架.go`（UTF-8 无 BOM），单文件同时实现 `--role server` 与 `--role client`；`c2.proto` 契约作为字符串常量内嵌于源码首段，可用 `protoc --go_out=. --go-grpc_out=.` 生成官方桩，本卡则用 `grpc.ServiceDesc` 与 `protowire` 直接实现与之 wire 兼容的编解码，使拼合后的单文件可直接 `go build`。

边界：全部示例只使用 `127.0.0.1`、自建测试服务、自签测试证书与占位符，不写真实域名、公网 IP、令牌、密钥或外部服务地址。服务端只按 `<HEARTBEAT_S>` 下发描述性演示 `TASK`（`lab-task:<seq>`），客户端只回演示 `RESULT`、发送 `PING` 并记录 `PONG`/`TASK`，**不执行命令、不创建进程、不写载荷文件**；TLS 模式强制校验证书链与主机名，不提供跳过校验开关，`insecure.NewCredentials()` 只用于 h2c 明文 HTTP/2 内网靶场。

配置注入、JSON Lines 日志、退出码与短码沿用 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。帧格式与 D03/D04 的关系见下文「调用链关键约定与易错点」第 7 点。本卡为静态撰写与官方文档核对，**未编译、未运行、未采集实机或抓包事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **proto 契约、生成命令与固定 HTTP/2 path**：`syntax = "proto3"; package c2;` 定义 `service C2 { rpc Session(stream Frame) returns (stream Frame); }` 与 `message Frame { uint64 seq = 1; uint32 type = 2; bytes payload = 3; }`，`type` 取 `TASK=1`、`RESULT=2`、`PING=3`、`PONG=4`（`0` 与未知值按 `E_TYPE` 拒绝）。`protoc --go_out=. --go-grpc_out=. c2.proto` 生成的桩把双向流方法映射为固定 `:path = /c2.C2/Session`、`:method = POST`、`content-type = application/grpc`（或 `application/grpc+proto`）、`te: trailers`；该路径与 `user-agent: grpc-go/1.6x` 是代理与 Zeek 侧最稳定的识别锚点。`seq` 由各发送方独立单调递增，用于把 `PONG` 与 `PING` 配对，不是 D03 的分片序号。
2. **5 字节长度前缀由 gRPC 自身承担**：gRPC 的 Length-Prefixed-Message 在每条 protobuf 消息前加 5 字节——1 字节压缩标志（`0`/`1`）+ 4 字节大端无符号长度，随后才是 `Frame` 的 protobuf 字节（字段 1/2 为 varint，字段 3 为 length-delimited `bytes`）。本卡不另写自定义帧头，避免与 gRPC 成帧冲突；`<MAX_FRAME>` 同时约束 protobuf 消息解码长度与 `grpc.MaxRecvMsgSize`/`grpc.MaxSendMsgSize`，超限时 gRPC 端返回 `codes.ResourceExhausted`，归类为 `E_FRAME`（`rc=3`）并停止本轮会话。抓包只应看到 HTTP/2 DATA 帧与 5 字节前缀，不能把 HTTP/2 帧长误当成应用层帧长。
3. **TLS ALPN=h2 与 h2c 边界**：服务端 `credentials.NewTLS(cfg)` 配 `tls.Config{NextProtos: []string{"h2"}, MinVersion: tls.VersionTLS12}` 并加载 `<TLS_CERT>`/`<TLS_KEY>`，客户端加载 `<TLS_CA>` 到 `RootCAs`、设 `ServerName=<C2_HOST>` 与 `NextProtos: []string{"h2"}`，握手在 Zeek `ssl.log` 中表现为 ALPN=h2。测试证书可用本机 `openssl` 自签 CA 后签发 SAN 含 `IP:127.0.0.1`（与 `<C2_HOST>` 一致）的服务端证书，密钥权限 0600，不提交入库。h2c 时服务端 `grpc.NewServer()` 不挂 `grpc.Creds` 并以 HTTP/2 prior-knowledge 明文服务，客户端 `insecure.NewCredentials()` 表示**明文 h2c 而非跳过 TLS 校验**；仅用于内网靶场或已解密的采集点，不导入生产模板。
4. **服务端单 Recv goroutine、发送队列与单 Send goroutine**：`Session(stream)` 处理函数自身是唯一的 `stream.Recv()` 读取者；收到的 `RESULT` 与 `PING→PONG` 响应写入容量 16 的 `sendCh` 发送队列；单独的发送 goroutine 是唯一的 `stream.Send()` 调用者，并从同一队列下发周期性演示 `TASK`。gRPC-go 允许同一流上 `SendMsg` 与 `RecvMsg` 并发，但禁止两个 goroutine 同时 `SendMsg`；队列满时入队分支监听 `ctx.Done()` 防止死锁。`stream.Recv()` 返回 `io.EOF` 是对端 `CloseSend()` 的正常结束，等待发送 goroutine 退出后返回 `nil`（gRPC 状态 `grpc-status: 0`）。
5. **客户端读写各一 goroutine 与两层心跳**：`grpc.NewClient(addr, WithTransportCredentials(...), WithKeepaliveParams(keepalive.ClientParameters{Time: time.Duration(<HEARTBEAT_S>)*time.Second, Timeout: 10*time.Second, PermitWithoutStream: true}))` 建连（v1.6x 的 `NewClient` 不主动握手，错误在 `Session(ctx)` 暴露），`newC2Client(conn).Session(ctx)` 打开双向流；写 goroutine 合并 `writeCh` 与心跳 ticker，每 `<HEARTBEAT_S>` 秒发一帧 `type=PING` 并是唯一的 `Send()` 调用者，读 goroutine 独占 `Recv()` 处理 `PONG`/`TASK`。传输层 keepalive 发 HTTP/2 PING 帧（由 `PermitWithoutStream: true` 保证无应用帧时仍发），应用层 `PING/PONG` 发 protobuf 帧；两层独立，前者保活连接与探测中间设备，后者验证端到端往返。服务端 `keepalive.EnforcementPolicy{MinTime: 10*time.Second, PermitWithoutStream: true}` 是 grpc-go 服务端强制的最小 PING 间隔：`MinTime` 小于 10s 会被服务端提升到 10s，客户端 `<HEARTBEAT_S>` 低于 10 会触发 GOAWAY `too_many_pings` 并陷入 `Unavailable` 重连，故本卡把 `<HEARTBEAT_S>` 下限定为 10 秒。
6. **断线分类与指数退避**：`io.EOF`、`codes.Unavailable(14)`、`codes.DeadlineExceeded(4)` 归类为可重试断线，按 1s、2s、4s、8s… 指数退避，上限 `<MAX_BACKOFF_S>`，等待可被 Ctrl+C/SIGTERM 中断；其余状态按 D02 直接退出（`Unauthenticated`/`PermissionDenied` → 4 `E_AUTH`/`E_PERM`；`InvalidArgument` → 1 `E_ARG`；`ResourceExhausted` → 3 `E_FRAME`；`Internal`/`Unknown` → 2 `E_INTERNAL`）。`codes.Canceled` 且来自本地停止信号时正常退出 0。
7. **四层配置与 D03/D04 关系**：配置合并顺序为命令行 > `CSKF_*` 环境变量 > JSON 字段（`--config`/`CSKF_CONFIG`，默认 `./cskf.json`）> 编译期默认宏（`go build -ldflags "-X main.default..."`，仅靶场值）。本卡按清单行的 proto 使用 `seq`/`type`/`payload` 三字段，与 D03 的 JSON `v/type/sid/tid/seq/total/enc/ts/data` 信封及 D04 的 `/register`、`/poll`、`/result` 接口**不同**，不自行扩展 proto 字段；退出码 0–4、短码 `E_*`、JSON Lines 日志字段与脱敏规则仍完全沿用 D02，日志中 `session_id`/`task_id` 恒为空串，`err` 只记短码与原因，不打印载荷。本骨架不含 `<AUTH_TOKEN>` 鉴权与命令执行模块。
8. **检测观测入口**：固定 `:path=/c2.C2/Session` 的 HTTP/2 长连接、ALPN=h2、gRPC 状态 trailers（`grpc-status: 0/14/4`）、`<HEARTBEAT_S>` 周期的 HTTP/2 keepalive PING 与自签证书链共同构成可观测面，逐项见文末「对应检测观测」。

## 配置、占位符与日志

占位符按 D02 第 2 节列出**本卡实际读取**的项；`<HEARTBEAT_S>`、`<MAX_BACKOFF_S>` 为清单行指定的卡内参数（JSON 字段、环境变量与宏命名按 D02 第 3 节规则推导，待登记 D02 第 2 节固定表）。四层优先级：`命令行 > CSKF_* > JSON 字段 > 编译期默认宏`。显式 `--config`/`CSKF_CONFIG` 指向的文件不存在或不可读退出 1（`E_ARG`，拒绝访问退出 4 `E_PERM`）；默认路径不存在跳过文件层；JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；格式非法或数值越界退出 1（`E_ARG`）。

| 占位符 | 类型与靶场默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 / 命令行 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` / `--config` | JSON 配置入口，≤1 MiB、UTF-8 无 BOM |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` / `--log-level` | 日志阈值过滤，低于该级别不写 |
| `<C2_HOST>` | host，默认 `127.0.0.1`；1–253 字符 `[A-Za-z0-9.-]` | `c2_host` | `CSKF_C2_HOST` | `defaultHost` / `--c2-host` | 客户端连接目标与 TLS `ServerName`；服务端监听地址 |
| `<C2_PORT>` | uint16，默认 `8443`；1–65535 | `c2_port` | `CSKF_C2_PORT` | `defaultPort` / `--c2-port` | gRPC 监听与连接端口 |
| `<HEARTBEAT_S>` | uint32 秒，默认 `10`；10–3600（grpc-go 服务端 `MinTime` 下限 10s） | `heartbeat_s` | `CSKF_HEARTBEAT_S` | `defaultHeartbeatS` / `--heartbeat-s` | keepalive `Time` 与应用层 `PING` 周期、服务端演示 `TASK` 周期 |
| `<MAX_BACKOFF_S>` | uint32 秒，默认 `60`；1–3600 | `max_backoff_s` | `CSKF_MAX_BACKOFF_S` | `defaultMaxBackoff` / `--max-backoff-s` | 断线指数退避上限 |
| `<MAX_FRAME>` | uint32 字节，默认 `1048576`；1024–4194304 | `max_frame` | `CSKF_MAX_FRAME` | `defaultMaxFrame` / `--max-frame` | 单帧 protobuf 上限与 `grpc.MaxRecvMsgSize` 基线 |
| `<TLS_CERT>` | path，默认 `./certs/server.crt`；≤260 字符 | `tls_cert` | `CSKF_TLS_CERT` | `defaultTLSCert` / `--tls-cert` | 服务端测试证书（仅 `--role server` TLS 模式） |
| `<TLS_KEY>` | path，默认 `./certs/server.key`；≤260 字符，权限 0600 | `tls_key` | `CSKF_TLS_KEY` | `defaultTLSKey` / `--tls-key` | 服务端测试私钥，不提交、不写日志（仅 TLS 模式） |
| `<TLS_CA>` | path，默认 `./certs/ca.crt`；≤260 字符 | `tls_ca` | `CSKF_TLS_CA` | `defaultTLSCA` / `--tls-ca` | 客户端校验服务端证书所用测试 CA（仅 `--role client` TLS 模式） |

本卡专有程序选项：`--role server|client`（必选运行模式，无配置层）、`--h2c`（显式启用明文 h2c，仅限内网靶场；开启后忽略 TLS 路径）、`--selftest`（只读配置与证书可读性自检，不监听、不建连、不写文件）、`--max-rounds N`（客户端最大重连轮数，`0` 为持续，便于靶场有限轮验证）、`--help`。

隔离靶场 `cskf.json` 示例（合法 JSON，仅本卡字段，不含密钥或凭据）：

```json
{
  "log_level": "INFO",
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "heartbeat_s": 10,
  "max_backoff_s": 60,
  "max_frame": 1048576,
  "tls_cert": "./certs/server.crt",
  "tls_key": "./certs/server.key",
  "tls_ca": "./certs/ca.crt"
}
```
条件：仅在隔离靶场临时目录使用；服务端只用 `tls_cert`/`tls_key`，客户端只用 `tls_ca`，测试证书与私钥不提交入库，测试结束删除。
检测/噪声：读取配置文件不产生网络行为；`config.loaded` 只记合并后的模式、级别与 TLS/h2c 标记，不打印私钥内容、载荷或真实地址。

两端结构化日志写到 `stderr`，每行一条 D02 第 4 节 JSON Lines（UTF-8 无 BOM、单条 ≤4 KiB、不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `grpcc2`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`（`E_*` 短码加原因）、`remote_addr`（`IP:端口`）、`bytes`、`duration_ms`。事件名：`config.loaded`、`selftest.ok`、`server.start`、`server.stop`、`session.open`、`frame.recv`、`frame.send`、`pong.recv`、`pong.timeout`、`session.eof`、`session.err`、`reconnect.backoff`、`client.stop`、`fatal`。不记录 `payload` 原文，只记字节数。

一条虚构的成功流程日志示例（时间戳与序号为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"grpcc2","event":"server.start","session_id":"","task_id":"","rc":0,"msg":"grpc server listening: tls","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.256Z","level":"INFO","component":"grpcc2","event":"session.open","session_id":"","task_id":"","rc":0,"msg":"bidi session opened: /c2.C2/Session","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:10.260Z","level":"INFO","component":"grpcc2","event":"pong.recv","session_id":"","task_id":"","rc":0,"msg":"PING/PONG matched: seq=1","remote_addr":"127.0.0.1:8443","bytes":18}
{"ts":"2026-12-22T08:00:20.411Z","level":"WARN","component":"grpcc2","event":"reconnect.backoff","session_id":"","task_id":"","rc":2,"msg":"codes.Unavailable(14): reconnect in 1s","err":"E_NET: stream unavailable","remote_addr":"127.0.0.1:8443","duration_ms":20000}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`remote_addr` 只记 `IP:端口`，`err` 只含短码与状态名，不含证书私钥与载荷。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；优雅停止后客户端写 `client.stop`、服务端写 `server.stop` |
| 1 | `E_ARG` | 未知参数或缺值；`--role` 非 `server`/`client`；`--config` 显式指定但不存在；`c2_host`/端口/`heartbeat_s`/`max_backoff_s`/`max_frame`/`log_level`/路径长度越界或格式非法；TLS 模式缺少对应证书路径；`codes.InvalidArgument` |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 监听或建连失败（非权限）；`io.EOF`、`codes.Unavailable(14)`、`codes.DeadlineExceeded(4)`、`pong.timeout` 触发退避重连且达到 `--max-rounds` 上限；`codes.Internal`/`codes.Unknown` |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_TYPE` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；字段类型不符、证书 PEM/链解析失败、CA 无有效证书（`E_VERIFY`）；帧超 `<MAX_FRAME>` 或 `codes.ResourceExhausted`（`E_FRAME`）；未知 `type`（`E_TYPE`） |
| 4 | `E_PERM` / `E_AUTH` | 证书/私钥/CA 文件读取被拒、端口绑定被拒（`E_PERM`）；`codes.Unauthenticated`/`codes.PermissionDenied`（`E_AUTH`） |

构建：`go build -o gRPC双向流骨架.bin gRPC双向流骨架.go`（Go 1.21+、grpc-go v1.6x、protobuf v1.3x；如需 protoc 官方桩，把第 1 段 `c2Proto` 写为 `c2.proto` 后执行 `protoc --go_out=. --go-grpc_out=. c2.proto`，本卡单文件已用 `grpc.ServiceDesc` + `protowire` 实现等价 wire 格式；只存源码，不提交编译产物与测试证书）。

校验：`go vet gRPC双向流骨架.go && go run gRPC双向流骨架.go --selftest --role client`，再以 `--role server --h2c --selftest` 复核服务端只读合并结果（退出 0 表示配置与证书路径可读；不监听、不建连、不写文件）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `gRPC双向流骨架.go`。

### 1. 文件头、c2.proto 契约与编译期默认配置

本段给出 `gRPC双向流骨架.go` 的包声明、全部依赖、`c2Proto` 契约常量、`type` 取值、固定 gRPC path、`Config` 结构与 D02 编译期默认宏等价项（可用 `-ldflags -X` 覆盖，仅靶场值）。`c2Proto` 与 `protoc --go_out=. --go-grpc_out=.` 生成的桩逐字段等价，供离线生成官方桩时直接落盘。

```go
// gRPC双向流骨架.go 第 1/12 段：文件头、c2.proto 契约与编译期默认配置
// R-C2X-59 gRPC 双向流 C2 骨架（Go 1.21+ / grpc-go v1.6x / protobuf v1.3x）
// 用途：在隔离靶场复现 service C2 { rpc Session(stream Frame) returns (stream Frame); }
//       的建连、PING/PONG、TASK/RESULT 收发、断线指数退避与检测观测面。
// 输入：--role server|client、--h2c、--selftest 与 D02 四层配置。
// 输出：stderr JSON Lines（D02 第 4 节）与退出码 0–4；不执行命令、不写载荷文件。
package main

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"os"
	"os/signal"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
	"unicode/utf8"

	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/credentials"
	"google.golang.org/grpc/credentials/insecure"
	"google.golang.org/grpc/keepalive"
	"google.golang.org/grpc/peer"
	"google.golang.org/grpc/status"
	"google.golang.org/protobuf/encoding/protowire"
)

// c2Proto 是 protoc --go_out=. --go-grpc_out=. 的输入契约；字段号固定，不可改动。
// 本卡以 grpc.ServiceDesc + protowire 实现同 wire 格式，因此单文件构建不依赖生成文件。
const c2Proto = `syntax = "proto3";
package c2;
option go_package = "cskf-lab/c2pb";
service C2 {
  rpc Session(stream Frame) returns (stream Frame);
}
message Frame {
  uint64 seq = 1;
  uint32 type = 2;
  bytes payload = 3;
}
`

// 帧类型常量与清单行 type 取值对应；0 保留为未定义类型，解码时按 E_TYPE 拒绝。
const (
	frameTypeTask   uint32 = 1
	frameTypeResult uint32 = 2
	frameTypePing   uint32 = 3
	frameTypePong   uint32 = 4
)

// grpcServicePath 是 package c2 / service C2 / rpc Session 生成的固定 HTTP/2 :path。
const grpcServicePath = "/c2.C2/Session"

// 编译期默认宏等价项（D02 第 6.2 节）：仅隔离靶场默认值，可用 -ldflags "-X main.defaultHost=..." 覆盖。
var (
	defaultHost       = "127.0.0.1"
	defaultPort       = 8443
	defaultHeartbeatS = 10
	defaultMaxBackoff = 60
	defaultMaxFrame   = 1048576
	defaultTLSCert    = "./certs/server.crt"
	defaultTLSKey     = "./certs/server.key"
	defaultTLSCA      = "./certs/ca.crt"
	defaultLogLevel   = "INFO"
	defaultCfgPath    = "./cskf.json"
)

// Config 保存四层合并与校验后的最终值；TLS 路径仅在 TLS 模式使用，h2c 模式仍校验长度但不读文件。
type Config struct {
	Host, Role, TLSCert, TLSKey, TLSCA, LogLevel, CfgPath string
	Port, HeartbeatS, MaxBackoffS, MaxFrame               uint32
	H2C, ExplicitCfg, Selftest                            bool
	MaxRounds                                             int
}
```
条件：见卡头前提；本段另需 Go 1.21+ 与 `go.mod` 中 `google.golang.org/grpc v1.6x`、`google.golang.org/protobuf v1.3x`（离线构建时使用本地模块缓存或 `vendor`）。
检测/噪声：无独立行为，随主流程（配置合并、服务启动或客户端建连）触发；本段只有编译期声明与常量，不产生文件、进程或网络事件。

### 2. 退出码映射、日志级别与 JSON Lines 输出

本段实现 D02 第 5.1 节短码到退出码的映射 `exitOf`、日志级别阈值 `levelOf`、`utcNow` 时间戳、`jesc` 字符串转义与 `Config.log`。日志固定字段按 D02 第 4 节输出，`session_id`/`task_id` 恒为空串，消息截断至 256 字符，不打印载荷、私钥或凭据。

```go
// gRPC双向流骨架.go 第 2/12 段：退出码映射、日志级别与 JSON Lines 输出
// exitOf：把 D02 第 5.2 节错误短码映射为第 5.1 节退出码分类 0–4；未知短码归 0，调用方只传本卡短码。
func exitOf(short string) int {
	switch short {
	case "E_ARG", "E_NOT_FOUND":
		return 1
	case "E_NET", "E_TIMEOUT", "E_RATE_LIMIT", "E_INTERNAL":
		return 2
	case "E_VERIFY", "E_FRAME", "E_JSON", "E_VERSION", "E_TYPE", "E_FRAG":
		return 3
	case "E_AUTH", "E_PERM":
		return 4
	}
	return 0
}

// levelOf：把级别名映射为 0..3 阈值；输入为配置值，返回 -1 表示非法枚举，由 resolveCfg 归 E_ARG。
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
	}
	return -1
}

// trunc：按字节上限截断单行日志文本，避免过长消息破坏 ≤4 KiB 的单条日志约束。
func trunc(s string, n int) string {
	if len(s) > n {
		return s[:n]
	}
	return s
}

// jesc：用 encoding/json 转义字符串并去掉外层双引号，供手写单行 JSON Lines 拼接使用；不产生换行。
func jesc(s string) string {
	b, _ := json.Marshal(s)
	return string(b[1 : len(b)-1])
}

// utcNow：返回 RFC 3339 UTC 毫秒时间戳（带 Z），与 D02 第 4.1 节口径一致。
func utcNow() string {
	return time.Now().UTC().Format("2006-01-02T15:04:05.000Z")
}

// log：按 <LOG_LEVEL> 过滤并写一行 D02 JSON Lines 到 stderr；输入级别、事件名、短码与可选字段，无返回值。
// 固定字段必出，可选字段仅在非空或非负时出现；session_id/task_id 恒空串，不新增扩展字段，不打印载荷。
func (c *Config) log(lvl, ev, sid, tid string, rc int, msg, errStr, remote string, nbytes, dur int) {
	if levelOf(lvl) < levelOf(c.LogLevel) {
		return
	}
	line := fmt.Sprintf(`{"ts":"%s","level":"%s","component":"grpcc2","event":"%s","session_id":"%s","task_id":"%s","rc":%d,"msg":"%s"`,
		utcNow(), lvl, ev, jesc(sid), jesc(tid), rc, jesc(trunc(msg, 256)))
	if errStr != "" {
		line += `,"err":"` + jesc(trunc(errStr, 256)) + `"`
	}
	if remote != "" {
		line += `,"remote_addr":"` + jesc(remote) + `"`
	}
	if nbytes >= 0 {
		line += `,"bytes":` + strconv.Itoa(nbytes)
	}
	if dur >= 0 {
		line += `,"duration_ms":` + strconv.Itoa(dur)
	}
	_, _ = io.WriteString(os.Stderr, line+"}\n")
}
```
条件：见卡头前提；本段另需 `stderr` 可写；写失败不影响退出码，`log_level` 须已在配置合并阶段校验为合法枚举。
检测/噪声：无独立行为，随主流程各阶段触发；日志为本程序自产记录而非系统遥测，重定向到文件时由调用方 shell 创建与写入。

### 3. 严格 JSON 配置文件读取

本段实现 `loadJSONFile`：以 `encoding/json.Decoder` 按 RFC 8259 解析顶层对象，拒绝 BOM、非 UTF-8、超 1 MiB、重复键、尾随数据与非法字面量，并把每个顶层值按「字符串 / 其他原始文本」分别保存，供上层做类型校验；返回 `(值表, 字符串标记表, 退出码, 短码)`。

```go
// gRPC双向流骨架.go 第 3/12 段：严格 JSON 配置文件读取
// loadJSONFile：读取 ≤1 MiB 的 UTF-8 无 BOM JSON 顶层对象；输入 path，输出顶层键原始值、是否字符串标记、
// 退出码（0 成功、1 E_ARG 文件缺失/不可读、3 E_JSON 语法或编码非法）与错误短码。
func loadJSONFile(path string) (map[string]string, map[string]bool, int, string) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, nil, 1, "E_ARG: config file not found or unreadable"
	}
	// 先排除体积、UTF-8 BOM 与非法 UTF-8，再进入 JSON 词法解析
	if len(data) > 1048576 || bytesHasBOM(data) || !utf8.Valid(data) {
		return nil, nil, 3, "E_JSON: size/BOM/UTF-8 invalid"
	}
	dec := json.NewDecoder(strings.NewReader(string(data)))
	dec.UseNumber()
	tok, err := dec.Token()
	if d, ok := tok.(json.Delim); err != nil || !ok || d != '{' {
		return nil, nil, 3, "E_JSON: top-level object required"
	}
	vals, isStr, seen := map[string]string{}, map[string]bool{}, map[string]bool{}
	// 逐对读取顶层键值；seen 表拒绝重复键，值原始文本留待 resolveCfg 按字段类型解析
	for dec.More() {
		kt, err := dec.Token()
		key, ok := kt.(string)
		if err != nil || !ok || seen[key] {
			return nil, nil, 3, "E_JSON: invalid or duplicate key"
		}
		seen[key] = true
		var raw json.RawMessage
		if err := dec.Decode(&raw); err != nil {
			return nil, nil, 3, "E_JSON: malformed value"
		}
		// 字符串值解码后保存纯文本；数字/布尔值保留规范化原始字面量并标记非字符串
		var s string
		if err := json.Unmarshal(raw, &s); err == nil {
			vals[key], isStr[key] = s, true
		} else {
			vals[key], isStr[key] = strings.TrimSpace(string(raw)), false
		}
	}
	// 顶层对象闭合后不得再有任何内容，包括第二个 JSON 对象或尾随逗号
	if _, err := dec.Token(); err != nil {
		return nil, nil, 3, "E_JSON: trailing data"
	}
	return vals, isStr, 0, ""
}

// bytesHasBOM：判断字节串是否以 UTF-8 BOM（EF BB BF）开头，BOM 在 JSON 中非法（RFC 8259）。
func bytesHasBOM(b []byte) bool {
	return len(b) >= 3 && b[0] == 0xEF && b[1] == 0xBB && b[2] == 0xBF
}
```
条件：见卡头前提；本段另需配置文件路径已按 `--config > CSKF_CONFIG > 默认 ./cskf.json` 解析，且显式路径缺失由上层归 `E_ARG`。
检测/噪声：无独立行为，随主流程（配置合并与 `--selftest`）触发；只读打开临时配置，不写盘、不建连；拒绝分支仅记 `fatal` 日志。

### 4. 四层配置合并与占位符校验

本段实现 `usage` 与 `resolveCfg`：先收集命令行显式项（`flag.Visit` 只记录显式给出的标志），再按 `命令行 > CSKF_* > JSON > 编译期默认宏` 合并十个占位符与运行选项，最后统一做字符集、范围、路径长度与 TLS 模式必填校验；任何失败按 D02 返回退出码 1 或 3。

```go
// gRPC双向流骨架.go 第 4/12 段：四层配置合并与占位符校验
// usage：向 stdout 打印本卡用法与四层优先级说明；由 --help 分支调用后退出 0。
func usage() {
	fmt.Printf("gRPC bidi-stream C2 skeleton (R-C2X-59, isolated lab only)\n" +
		"  --role server|client    run mode (required)\n" +
		"  --config FILE           JSON config (CLI > CSKF_* > JSON > macro)\n" +
		"  --c2-host H --c2-port P target / listen host and port\n" +
		"  --heartbeat-s S         keepalive/client PING period, 10..3600\n" +
		"  --max-backoff-s S       reconnect backoff cap, 1..3600\n" +
		"  --max-frame N           protobuf frame limit, 1024..4194304\n" +
		"  --tls-cert F --tls-key F --tls-ca F  lab test certificate paths\n" +
		"  --h2c                   cleartext HTTP/2 prior-knowledge (lab only)\n" +
		"  --selftest              read-only config/PEM check; no listen/dial\n" +
		"  --max-rounds N          client reconnect cap (0 = unlimited)\n" +
		"  --log-level L           DEBUG|INFO|WARN|ERROR\n")
}

// resolveCfg：完成 D02 四层合并与全部占位符校验；输出最终配置、退出码与错误短码。
// 失败分支：命令行解析错或非枚举/越界/格式非法 → 1 E_ARG；JSON 非法 → 3 E_JSON；字段类型不符 → 3 E_VERIFY。
func resolveCfg() (Config, int, string) {
	c := Config{}
	fs := flag.NewFlagSet("grpcc2", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	// FlagSet 默认值即编译期默认宏等价项，显式性由 fs.Visit 判断
	cRole := fs.String("role", "", "server or client")
	cHost := fs.String("c2-host", defaultHost, "host")
	cPort := fs.Int("c2-port", defaultPort, "port")
	cHB := fs.Int("heartbeat-s", defaultHeartbeatS, "heartbeat seconds")
	cBO := fs.Int("max-backoff-s", defaultMaxBackoff, "backoff cap seconds")
	cMF := fs.Int("max-frame", defaultMaxFrame, "max frame bytes")
	cCert := fs.String("tls-cert", defaultTLSCert, "server cert")
	cKey := fs.String("tls-key", defaultTLSKey, "server key")
	cCA := fs.String("tls-ca", defaultTLSCA, "client CA")
	cLevel := fs.String("log-level", defaultLogLevel, "log level")
	cPath := fs.String("config", defaultCfgPath, "config path")
	cH2C := fs.Bool("h2c", false, "cleartext h2c")
	cSelf := fs.Bool("selftest", false, "read-only self test")
	cRounds := fs.Int("max-rounds", 0, "client reconnect cap")
	// 先处理 -h/--help：直接打印用法并退出 0，不进入配置合并
	for _, a := range os.Args[1:] {
		if a == "-h" || a == "--help" {
			usage()
			os.Exit(0)
		}
	}
	if err := fs.Parse(os.Args[1:]); err != nil || fs.NArg() > 0 {
		return c, 1, "E_ARG: bad command line"
	}
	cli := map[string]string{}
	fs.Visit(func(f *flag.Flag) { cli[f.Name] = f.Value.String() })
	// 第四层（编译默认）先落入 Config，再由更高优先级层按字段覆盖
	c.Host, c.TLSCert, c.TLSKey, c.TLSCA, c.LogLevel, c.CfgPath =
		*cHost, *cCert, *cKey, *cCA, *cLevel, *cPath
	c.Port, c.HeartbeatS, c.MaxBackoffS, c.MaxFrame =
		uint32(*cPort), uint32(*cHB), uint32(*cBO), uint32(*cMF)
	c.Role, c.H2C, c.Selftest, c.MaxRounds = *cRole, *cH2C, *cSelf, *cRounds
	// 配置文件入口按 CLI > CSKF_CONFIG > 默认宏解析；显式路径缺失由 loadJSONFile 归 E_ARG
	if v, ok := cli["config"]; ok {
		c.CfgPath, c.ExplicitCfg = v, true
	} else if e := os.Getenv("CSKF_CONFIG"); e != "" {
		c.CfgPath, c.ExplicitCfg = e, true
	}
	needLoad := c.ExplicitCfg
	if !needLoad {
		_, err := os.Stat(c.CfgPath)
		needLoad = err == nil
	}
	js, isStr := map[string]string{}, map[string]bool{}
	if needLoad {
		code, short := 0, ""
		if js, isStr, code, short = loadJSONFile(c.CfgPath); code != 0 {
			return c, code, short
		}
	}
	// pick：按四层优先级取原始值，并返回该值是否与期望类型一致
	pick := func(key, env string, wantStr bool) (string, bool) {
		if v, ok := cli[key]; ok {
			return v, true
		}
		if e := os.Getenv(env); e != "" {
			return e, true
		}
		if v, ok := js[key]; ok {
			return v, isStr[key] == wantStr
		}
		return "", false
	}
	// applyText/applyNum：仅在高层出现该字段时覆盖默认值；JSON 类型不符归 E_VERIFY（rc=3）
	applyText := func(dst *string, key, env string) (int, string) {
		v, ok := pick(key, env, true)
		if !ok {
			return 3, "E_VERIFY: " + key + " must be string"
		}
		*dst = v
		return 0, ""
	}
	applyNum := func(dst *uint32, key, env string) (int, string) {
		v, ok := pick(key, env, false)
		if !ok {
			return 3, "E_VERIFY: " + key + " must be number"
		}
		n, err := strconv.ParseUint(v, 10, 64)
		if err != nil || n > 0xFFFFFFFF {
			return 3, "E_VERIFY: " + key + " invalid unsigned integer"
		}
		*dst = uint32(n)
		return 0, ""
	}
	var code int
	var short string
	for _, item := range []struct {
		dst *string
		key string
		env string
	}{
		{&c.Host, "c2-host", "CSKF_C2_HOST"}, {&c.TLSCert, "tls-cert", "CSKF_TLS_CERT"},
		{&c.TLSKey, "tls-key", "CSKF_TLS_KEY"}, {&c.TLSCA, "tls-ca", "CSKF_TLS_CA"},
		{&c.LogLevel, "log-level", "CSKF_LOG_LEVEL"},
	} {
		if code, short = applyText(item.dst, item.key, item.env); code != 0 {
			return c, code, short
		}
	}
	for _, item := range []struct {
		dst *uint32
		key string
		env string
	}{
		{&c.Port, "c2-port", "CSKF_C2_PORT"}, {&c.HeartbeatS, "heartbeat-s", "CSKF_HEARTBEAT_S"},
		{&c.MaxBackoffS, "max-backoff-s", "CSKF_MAX_BACKOFF_S"}, {&c.MaxFrame, "max-frame", "CSKF_MAX_FRAME"},
	} {
		if code, short = applyNum(item.dst, item.key, item.env); code != 0 {
			return c, code, short
		}
	}
	if c.Role != "server" && c.Role != "client" || c.MaxRounds < 0 || c.MaxRounds > 10000 {
		return c, 1, "E_ARG: role or max_rounds invalid"
	}
	// 数值范围：grpc-go 服务端强制 PING 间隔下限 10s，<HEARTBEAT_S> 低于 10 会被 GOAWAY
	if c.Port < 1 || c.HeartbeatS < 10 || c.HeartbeatS > 3600 ||
		c.MaxBackoffS < 1 || c.MaxBackoffS > 3600 || c.MaxFrame < 1024 || c.MaxFrame > 4194304 {
		return c, 1, "E_ARG: port/heartbeat_s/max_backoff_s/max_frame out of range"
	}
	if levelOf(c.LogLevel) < 0 || len(c.Host) < 1 || len(c.Host) > 253 || strings.Contains(c.Host, "..") ||
		strings.HasPrefix(c.Host, ".") || strings.HasSuffix(c.Host, ".") ||
		!regexp.MustCompile(`^[A-Za-z0-9.-]+$`).MatchString(c.Host) {
		return c, 1, "E_ARG: log_level or c2_host format invalid"
	}
	// 路径字段只允许相对/绝对路径且 ≤260 字符，不读取路径内容
	for _, p := range []string{c.TLSCert, c.TLSKey, c.TLSCA} {
		if len(p) > 260 {
			return c, 1, "E_ARG: TLS path too long"
		}
	}
	return c, 0, ""
}
```
条件：见卡头前提；`--role` 为必选运行模式，`--h2c` 仅限内网靶场；证书文件可读性在启动或 `--selftest` 阶段按角色分别检查。
检测/噪声：无独立行为，随主流程（配置合并、自检与启动）触发；`--help` 打印用法后退出 0，不读取配置文件；失败仅写 `fatal` 日志，不打印配置原文或私钥。

### 5. protobuf Frame 编解码与 gRPC Codec

本段用 `protowire` 逐字段实现 `Frame`（`seq=1` varint、`type=2` varint、`payload=3` bytes）的严格编解码，并提供 `frameCodec` 实现 `grpc.Codec`（`Name()` 返回 `"proto"`，内容为标准 `application/grpc` 系列）。外层 5 字节压缩标志与大端长度前缀由 gRPC 传输层自动附加，本段只处理 protobuf 消息体；未知 proto3 字段跳过，非法线格式归 `E_FRAME`，未知 `type` 归 `E_TYPE`。

```go
// gRPC双向流骨架.go 第 5/12 段：protobuf Frame 编解码与 gRPC Codec
// Frame 与 c2.proto 的 message Frame 逐字段一致；服务端与客户端共用，不新增字段。
type Frame struct {
	Seq     uint64
	Type    uint32
	Payload []byte
}

// validFrameType：只允许清单行给定的 TASK/RESULT/PING/PONG 四种 type，其余（含 0）拒绝。
func validFrameType(t uint32) bool {
	return t == frameTypeTask || t == frameTypeResult || t == frameTypePing || t == frameTypePong
}

// frameTypeName：把 type 数值转成日志用短名；未知类型返回 "UNKNOWN"，不暴露载荷内容。
func frameTypeName(t uint32) string {
	switch t {
	case frameTypeTask:
		return "TASK"
	case frameTypeResult:
		return "RESULT"
	case frameTypePing:
		return "PING"
	case frameTypePong:
		return "PONG"
	}
	return "UNKNOWN"
}

// encodeFrame：按字段号 1/2/3 组装 protobuf 字节并检查 <MAX_FRAME>；输入 Frame 与长度上限，输出字节或 E_FRAME 错误。
// payload 为空时省略字段 3（proto3 默认值不序列化），与 protoc 生成代码的编码结果一致。
func encodeFrame(f Frame, maxFrame uint32) ([]byte, error) {
	if !validFrameType(f.Type) {
		return nil, errors.New("E_TYPE: invalid frame type")
	}
	b := protowire.AppendTag(nil, 1, protowire.VarintType)
	b = protowire.AppendVarint(b, f.Seq)
	b = protowire.AppendTag(b, 2, protowire.VarintType)
	b = protowire.AppendVarint(b, uint64(f.Type))
	if len(f.Payload) > 0 {
		b = protowire.AppendTag(b, 3, protowire.BytesType)
		b = protowire.AppendBytes(b, f.Payload)
	}
	if uint32(len(b)) > maxFrame {
		return nil, fmt.Errorf("E_FRAME: encoded frame exceeds max_frame=%d", maxFrame)
	}
	return b, nil
}

// decodeFrame：严格解析 protobuf Frame 字节；输入消息体与 <MAX_FRAME>，输出 Frame 或 E_FRAME/E_TYPE 错误。
// 重复字段按 proto3 末值覆盖；未知字段用 ConsumeFieldValue 跳过以保持向前兼容；type 须在四种取值内。
func decodeFrame(data []byte, maxFrame uint32) (Frame, error) {
	if len(data) == 0 || uint32(len(data)) > maxFrame {
		return Frame{}, fmt.Errorf("E_FRAME: empty or oversized frame (len=%d)", len(data))
	}
	var f Frame
	for p := 0; p < len(data); {
		num, typ, n := protowire.ConsumeTag(data[p:])
		if n < 0 {
			return Frame{}, errors.New("E_FRAME: invalid protobuf tag")
		}
		p += n
		switch num {
		case 1: // seq: uint64 varint
			if typ != protowire.VarintType {
				return Frame{}, errors.New("E_FRAME: seq wire type mismatch")
			}
			v, m := protowire.ConsumeVarint(data[p:])
			if m < 0 {
				return Frame{}, errors.New("E_FRAME: truncated seq varint")
			}
			f.Seq, p = v, p+m
		case 2: // type: uint32 varint
			if typ != protowire.VarintType {
				return Frame{}, errors.New("E_FRAME: type wire type mismatch")
			}
			v, m := protowire.ConsumeVarint(data[p:])
			if m < 0 || v > 0xFFFFFFFF {
				return Frame{}, errors.New("E_FRAME: invalid type varint")
			}
			f.Type, p = uint32(v), p+m
		case 3: // payload: bytes，复制独立切片避免引用 gRPC 接收缓冲
			if typ != protowire.BytesType {
				return Frame{}, errors.New("E_FRAME: payload wire type mismatch")
			}
			v, m := protowire.ConsumeBytes(data[p:])
			if m < 0 {
				return Frame{}, errors.New("E_FRAME: truncated payload bytes")
			}
			f.Payload, p = append([]byte(nil), v...), p+m
		default: // proto3 未知字段跳过，不把扩展字段当成非法帧
			m := protowire.ConsumeFieldValue(num, typ, data[p:])
			if m < 0 {
				return Frame{}, errors.New("E_FRAME: malformed unknown field")
			}
			p += m
		}
	}
	if !validFrameType(f.Type) {
		return Frame{}, fmt.Errorf("E_TYPE: unknown frame type %d", f.Type)
	}
	return f, nil
}

// frameCodec：实现 grpc.Codec；Name() 返回 "proto" 使 content-type 保持标准 application/grpc(+proto)。
// 服务端 grpc.ForceCodec 与客户端 grpc.WithDefaultCallOptions(grpc.ForceCodec(...)) 均使用本编解码器。
type frameCodec struct{ maxFrame uint32 }

func (c frameCodec) Name() string { return "proto" }

// Marshal：输入 *Frame，输出 protobuf 字节；gRPC 随后自行加 5 字节压缩标志与大端长度前缀。
func (c frameCodec) Marshal(v any) ([]byte, error) {
	f, ok := v.(*Frame)
	if !ok {
		return nil, errors.New("E_FRAME: codec expects *Frame")
	}
	return encodeFrame(*f, c.maxFrame)
}

// Unmarshal：输入 gRPC 去掉 5 字节前缀后的消息体，解码后写回 *Frame；失败原因由 gRPC 转为流状态错误。
func (c frameCodec) Unmarshal(data []byte, v any) error {
	f, ok := v.(*Frame)
	if !ok {
		return errors.New("E_FRAME: codec expects *Frame")
	}
	decoded, err := decodeFrame(data, c.maxFrame)
	if err != nil {
		return err
	}
	*f = decoded
	return nil
}
```
条件：见卡头前提；本段另需 protobuf v1.3x 的 `encoding/protowire`；服务端与客户端 `<MAX_FRAME>` 须一致，否则大帧会被对端拒收。
检测/噪声：无独立网络行为，随主流程（`Send`/`Recv`）触发；抓包可见 gRPC 自行添加的 1 字节压缩标志 `0x00` + 4 字节大端长度，本段不产生额外帧头。

### 6. gRPC 服务描述与生成桩等价接口

本段按 `protoc --go_out=. --go-grpc_out=.` 生成代码的形状定义 `C2Server`、`C2_SessionServer`、`c2SessionServer` 包装与 `grpc.ServiceDesc`（`ServerStreams`/`ClientStreams` 均为 `true`），以及客户端 `Session(ctx)` 打开双向流的调用入口。这样单文件无需生成代码即可与官方桩互通。

```go
// gRPC双向流骨架.go 第 6/12 段：gRPC 服务描述与生成桩等价接口
// C2_SessionServer 对应 protoc 生成的 bidi 流服务端接口：Send/Recv 各只由一个 goroutine 调用。
type C2_SessionServer interface {
	Send(*Frame) error
	Recv() (*Frame, error)
}

// C2Server 对应 protoc 生成的 C2 服务接口；Session 处理单条双向流。
type C2Server interface {
	Session(C2_SessionServer) error
}

// c2SessionServer 把 grpc.ServerStream 的 SendMsg/RecvMsg 包装成强类型 Frame 接口。
type c2SessionServer struct {
	grpc.ServerStream
}

func (s *c2SessionServer) Send(f *Frame) error { return s.SendMsg(f) }

func (s *c2SessionServer) Recv() (*Frame, error) {
	f := new(Frame)
	if err := s.RecvMsg(f); err != nil {
		return nil, err
	}
	return f, nil
}

// registerC2Session 为 grpc.ServiceDesc.Streams[0].Handler 的入口，断言服务端实现 C2Server 后调用 Session。
func registerC2Session(srv interface{}, stream grpc.ServerStream) error {
	impl, ok := srv.(C2Server)
	if !ok {
		return errors.New("E_INTERNAL: service implementation does not satisfy C2Server")
	}
	return impl.Session(&c2SessionServer{ServerStream: stream})
}

// c2ServiceDesc 与 c2.proto 的 package c2 / service C2 对齐；Metadata 仅作源码定位提示。
var c2ServiceDesc = grpc.ServiceDesc{
	ServiceName: "c2.C2",
	HandlerType: (*C2Server)(nil),
	Streams: []grpc.StreamDesc{{
		StreamName:    "Session",
		Handler:       registerC2Session,
		ServerStreams: true,
		ClientStreams: true,
	}},
	Metadata: "c2.proto",
}

// c2Client 对应 protoc 生成的客户端存根，仅暴露本卡需要的 Session 双向流方法。
type c2Client struct{ cc grpc.ClientConnInterface }

func newC2Client(cc grpc.ClientConnInterface) *c2Client { return &c2Client{cc: cc} }

// Session：用 grpc.ClientConnInterface.NewStream 打开 /c2.C2/Session；返回 ClientStream，错误由上层分类重连。
func (c *c2Client) Session(ctx context.Context) (grpc.ClientStream, error) {
	return c.cc.NewStream(ctx, &grpc.StreamDesc{
		StreamName:    "Session",
		ServerStreams: true,
		ClientStreams: true,
	}, grpcServicePath)
}
```
条件：见卡头前提；`grpc.ServiceDesc` 的 `ServiceName` 与 `grpcServicePath` 必须与 `c2.proto` 的 `package`/`service`/`rpc` 一致，否则对端回 `Unimplemented(12)`。
检测/噪声：无独立行为，随主流程（服务端注册与客户端 `Session(ctx)`）触发；每次建流在 HTTP/2 上表现为 `POST /c2.C2/Session`。

### 7. TLS 凭据、h2c 判定与 keepalive 执行策略

本段按角色构造凭据：TLS 模式服务端加载 `<TLS_CERT>`/`<TLS_KEY>`、客户端加载 `<TLS_CA>` 并校验 `ServerName`，`NextProtos` 固定 `[]string{"h2"}` 以显式协商 ALPN=h2；h2c 模式两端使用 `insecure.NewCredentials()`（明文 HTTP/2 prior-knowledge，不是跳过 TLS 校验）。同时给出服务端 `keepalive.EnforcementPolicy` 与客户端 `keepalive.ClientParameters` 的匹配口径。

```go
// gRPC双向流骨架.go 第 7/12 段：TLS 凭据、h2c 判定与 keepalive 执行策略
// serverCredentials：为服务端构造 TLS 凭据；输入 Config，输出 TransportCredentials、退出码与错误短码。
// 失败分支：证书/私钥缺失 → 1 E_ARG；读取被拒 → 4 E_PERM；PEM 或密钥对不匹配 → 3 E_VERIFY。
func serverCredentials(cfg Config) (credentials.TransportCredentials, int, string) {
	if cfg.H2C {
		return insecure.NewCredentials(), 0, ""
	}
	cert, err := tls.LoadX509KeyPair(cfg.TLSCert, cfg.TLSKey)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, 1, "E_ARG: tls_cert or tls_key not found"
		}
		if os.IsPermission(err) {
			return nil, 4, "E_PERM: tls_cert or tls_key read denied"
		}
		return nil, 3, "E_VERIFY: invalid test cert/key pair"
	}
	// 只协商 HTTP/2；MinVersion TLS 1.2，配合测试 CA 完成服务端身份校验
	tlsCfg := &tls.Config{
		Certificates: []tls.Certificate{cert},
		MinVersion:   tls.VersionTLS12,
		NextProtos:   []string{"h2"},
	}
	return credentials.NewTLS(tlsCfg), 0, ""
}

// clientCredentials：为客户端构造严格校验证书的 TLS 凭据；输入 Config，输出凭据、退出码与错误短码。
// ServerName 取 <C2_HOST>，证书 SAN 必须匹配；不设 InsecureSkipVerify，h2c 时返回 insecure.NewCredentials()。
func clientCredentials(cfg Config) (credentials.TransportCredentials, int, string) {
	if cfg.H2C {
		return insecure.NewCredentials(), 0, ""
	}
	pem, err := os.ReadFile(cfg.TLSCA)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, 1, "E_ARG: tls_ca not found"
		}
		if os.IsPermission(err) {
			return nil, 4, "E_PERM: tls_ca read denied"
		}
		return nil, 3, "E_VERIFY: tls_ca unreadable"
	}
	pool := x509.NewCertPool()
	// AppendCertsFromPEM 为 false 说明文件无可用 PEM 证书，直接拒绝建连
	if !pool.AppendCertsFromPEM(pem) {
		return nil, 3, "E_VERIFY: no valid PEM certificate in tls_ca"
	}
	tlsCfg := &tls.Config{
		RootCAs:    pool,
		ServerName: cfg.Host,
		MinVersion: tls.VersionTLS12,
		NextProtos: []string{"h2"},
	}
	return credentials.NewTLS(tlsCfg), 0, ""
}

// enforcePolicy：服务端 keepalive 执行策略；MinTime 10s 是 grpc-go 下限，PermitWithoutStream 放行空流 PING。
// 客户端 <HEARTBEAT_S> < 10 会被服务端判 too_many_pings 并 GOAWAY，因此 resolveCfg 限制下界为 10。
func enforcePolicy() keepalive.EnforcementPolicy {
	return keepalive.EnforcementPolicy{
		MinTime:             10 * time.Second,
		PermitWithoutStream: true,
	}
}

// clientKeepalive：客户端传输层 keepalive 参数；Time=<HEARTBEAT_S>、Timeout=10s、PermitWithoutStream=true。
func clientKeepalive(cfg Config) keepalive.ClientParameters {
	return keepalive.ClientParameters{
		Time:                time.Duration(cfg.HeartbeatS) * time.Second,
		Timeout:             10 * time.Second,
		PermitWithoutStream: true,
	}
}
```
条件：见卡头前提；TLS 模式需自建测试 CA 与 SAN 含 `<C2_HOST>` 的服务端证书，客户端信任 `<TLS_CA>`；h2c 模式仅限内网靶场。
检测/噪声：TLS 模式在 `ssl.log`/抓包中呈现 ALPN=h2、自签 CA 颁发者与 SNI=`<C2_HOST>`；h2c 模式无 TLS 握手，`:path=/c2.C2/Session` 与 HTTP/2 PING 在解密或明文采集点可见。

### 8. 服务端 Session 处理：单 Recv goroutine 与发送队列

本段实现 `c2ServiceImpl.Session`：处理函数自身是唯一的 `stream.Recv()` 读取者，把收到的 `RESULT` 与 `PING→PONG` 写入容量 16 的 `sendCh`；另一个 goroutine 独占 `stream.Send()`，并从同一队列与周期性演示 `TASK` 定时器中取帧下发。`io.EOF` 视为正常结束并等待发送 goroutine 收束，其他错误按 gRPC 状态映射后返回，由 gRPC 写出状态 trailers。

```go
// gRPC双向流骨架.go 第 8/12 段：服务端 Session 处理（单 Recv goroutine + 发送队列 + 单 Send goroutine）
// c2ServiceImpl 实现 C2Server；仅维护配置与日志，不保存会话状态、不执行命令。
type c2ServiceImpl struct{ cfg Config }

// Session：处理单条双向流；输入 C2_SessionServer，返回 nil 表示正常 EOF，返回非 nil 时 gRPC 发送状态 trailers。
// 关键约束：Recv 只在本 goroutine 调用，Send 只在发送 goroutine 调用，队列满时以 ctx.Done() 防止死锁。
func (s *c2ServiceImpl) Session(stream C2_SessionServer) error {
	start := time.Now()
	remote := ""
	// peer.FromContext 仅取对端 IP:端口用于日志，不写入文件或网络响应
	if p, ok := peer.FromContext(stream.Context()); ok {
		remote = p.Addr.String()
	}
	ctx, cancel := context.WithCancel(stream.Context())
	defer cancel()
	s.cfg.log("INFO", "session.open", "", "", 0, "bidi session opened: "+grpcServicePath, "", remote, -1, -1)
	sendCh := make(chan Frame, 16)
	var wg sync.WaitGroup
	wg.Add(1)
	// 发送 goroutine：唯一的 stream.Send 调用者，合并发送队列与周期性演示 TASK
	go func() {
		defer wg.Done()
		ticker := time.NewTicker(time.Duration(s.cfg.HeartbeatS) * time.Second)
		defer ticker.Stop()
		var taskSeq uint64
		for {
			select {
			case <-ctx.Done(): // 流结束或 Recv 出错：立刻收束发送循环
				return
			case <-ticker.C: // 每 <HEARTBEAT_S> 秒下发一条描述性演示 TASK，不含命令内容
				taskSeq++
				f := Frame{Seq: taskSeq, Type: frameTypeTask,
					Payload: []byte(fmt.Sprintf("lab-task:%d", taskSeq))}
				if err := stream.Send(&f); err != nil {
					s.cfg.log("WARN", "frame.send", "", "", 2, "TASK send failed",
						"E_NET: "+status.Code(err).String(), remote, len(f.Payload), -1)
					cancel()
					return
				}
				s.cfg.log("DEBUG", "frame.send", "", "", 0, "TASK sent", "", remote, len(f.Payload), -1)
			case f := <-sendCh: // 下发来自 Recv 的结果与 PONG 回复
				if err := stream.Send(&f); err != nil {
					s.cfg.log("WARN", "frame.send", "", "", 2, "queued frame send failed",
						"E_NET: "+status.Code(err).String(), remote, len(f.Payload), -1)
					cancel()
					return
				}
				s.cfg.log("DEBUG", "frame.send", "", "", 0, frameTypeName(f.Type)+" sent", "", remote, len(f.Payload), -1)
			}
		}
	}()
	// enqueue：队列满或上下文取消时返回 false，避免 Recv 循环阻塞在满队列上
	enqueue := func(f Frame) bool {
		select {
		case sendCh <- f:
			return true
		case <-ctx.Done():
			return false
		}
	}
	for {
		f, err := stream.Recv()
		if err != nil {
			cancel()
			wg.Wait() // 等待唯一发送 goroutine 退出后再返回，避免并发使用已结束的 stream
			if errors.Is(err, io.EOF) {
				s.cfg.log("INFO", "session.eof", "", "", 0, "client CloseSend; session ended",
					"", remote, -1, int(time.Since(start).Milliseconds()))
				return nil
			}
			code, short := statusToExit(err)
			s.cfg.log("WARN", "session.err", "", "", code, "recv failed",
				short+": "+status.Code(err).String(), remote, -1, int(time.Since(start).Milliseconds()))
			return err
		}
		s.cfg.log("DEBUG", "frame.recv", "", "", 0, frameTypeName(f.Type)+" received",
			"", remote, len(f.Payload), -1)
		switch f.Type {
		case frameTypePing: // 应用层心跳回执：用同一 seq 回 PONG，便于客户端配对
			if !enqueue(Frame{Seq: f.Seq, Type: frameTypePong}) {
				return ctx.Err()
			}
		case frameTypeResult: // 结果送发送队列，由单 Send goroutine 统一下发
			if !enqueue(*f) {
				return ctx.Err()
			}
		case frameTypePong: // 服务端作被动方，仅记日志，不回发
			s.cfg.log("DEBUG", "pong.recv", "", "", 0, "PONG received", "", remote, len(f.Payload), -1)
		default: // 客户端不应下发 TASK，未知 type 由 codec 已拒；此处兜底记 E_TYPE
			s.cfg.log("WARN", "frame.type_invalid", "", "", 3, "unexpected frame type from client",
				"E_TYPE: "+frameTypeName(f.Type), remote, len(f.Payload), -1)
		}
	}
}
```
条件：见卡头前提；服务端仅处理两类合法输入（`PING`/`RESULT`），`<HEARTBEAT_S>` 须 ≥10 以匹配 `enforcePolicy()`。
检测/噪声：单条 HTTP/2 长连接上持续出现 `/c2.C2/Session` 双向 DATA 帧；按 `<HEARTBEAT_S>` 周期可见下行 `TASK` 与 `PING→PONG` 往返，关闭时 gRPC trailers 为 `grpc-status: 0`（正常 EOF）或对应错误码。

### 9. 服务端启动、优雅停止与模式分派

本段实现 `runServer`：按 `cfg.H2C` 决定是否挂 `grpc.Creds`，配置 `grpc.ForceCodec`、`MaxRecvMsgSize`/`MaxSendMsgSize` 与 `KeepaliveEnforcementPolicy`，注册 `c2ServiceDesc` 后在 `<C2_HOST>:<C2_PORT>` 监听；SIGINT/SIGTERM 触发 `GracefulStop` 并写 `server.stop`。

```go
// gRPC双向流骨架.go 第 9/12 段：服务端启动、优雅停止与模式分派
// runServer：启动 gRPC 服务端直到信号停止或 Serve 失败；输入 Config，返回 D02 退出码 0–4。
// 失败分支：凭据装载失败按 serverCredentials 返回；net.Listen 权限拒绝 → 4 E_PERM，其他 → 2 E_NET。
func runServer(cfg Config) int {
	creds, code, short := serverCredentials(cfg)
	if code != 0 {
		cfg.log("ERROR", "fatal", "", "", code, "server credentials rejected", short, "", -1, -1)
		return code
	}
	addr := fmt.Sprintf("%s:%d", cfg.Host, cfg.Port)
	// 强制使用 Frame 编解码；最大消息上限按 <MAX_FRAME> + 64 字节余量，避免恰好卡在边界
	opts := []grpc.ServerOption{
		grpc.ForceCodec(frameCodec{maxFrame: cfg.MaxFrame}),
		grpc.MaxRecvMsgSize(int(cfg.MaxFrame) + 64),
		grpc.MaxSendMsgSize(int(cfg.MaxFrame) + 64),
		grpc.KeepaliveEnforcementPolicy(enforcePolicy()),
	}
	mode := "tls"
	if cfg.H2C {
		// h2c 仅明文内网靶场：不挂 grpc.Creds，grpc-go 服务端以 HTTP/2 prior-knowledge 服务
		mode = "h2c"
		cfg.log("WARN", "config.loaded", "", "", 0,
			"h2c cleartext enabled (isolated lab only)", "", addr, -1, -1)
	} else {
		opts = append(opts, grpc.Creds(creds))
	}
	srv := grpc.NewServer(opts...)
	srv.RegisterService(&c2ServiceDesc, &c2ServiceImpl{cfg: cfg})
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		c, sc := 2, "E_NET: "+err.Error()
		if errors.Is(err, syscall.EACCES) || errors.Is(err, syscall.EPERM) {
			c, sc = 4, "E_PERM: "+err.Error()
		}
		cfg.log("ERROR", "fatal", "", "", c, "listen failed", sc, addr, -1, -1)
		return c
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	// 信号到达后在 5s 内优雅停服，超时则强制 Stop，避免残留监听端口
	go func() {
		<-ctx.Done()
		done := make(chan struct{})
		go func() { srv.GracefulStop(); close(done) }()
		select {
		case <-done:
		case <-time.After(5 * time.Second):
			srv.Stop()
		}
	}()
	cfg.log("INFO", "server.start", "", "", 0, "grpc server listening: "+mode, "", addr, -1, -1)
	if err := srv.Serve(ln); err != nil && !errors.Is(err, grpc.ErrServerStopped) {
		cfg.log("ERROR", "fatal", "", "", 2, "Serve failed", "E_NET: "+err.Error(), addr, -1, -1)
		return 2
	}
	cfg.log("INFO", "server.stop", "", "", 0, "server stopped cleanly", "", addr, -1, -1)
	return 0
}

// roleOf：--role 已在 resolveCfg 校验，这里仅作显式分派；返回 0–4 退出码。
func roleOf(cfg Config) int {
	if cfg.Role == "server" {
		return runServer(cfg)
	}
	return runClient(cfg)
}
```
条件：见卡头前提；服务端只接受回环或隔离网段绑定，`--h2c` 仅限内网靶场；`<C2_PORT>` 不冲突且未被防火墙阻断。
检测/噪声：监听端口出现长期 ESTABLISHED 的 HTTP/2 连接；Sysmon 3（默认禁用）可见服务端进程接收连接，代理或 Zeek 在非 443 端口上可见 `content-type: application/grpc` 与固定 `:path`。

### 10. 客户端单会话：读写各一 goroutine 与应用层心跳

本段实现 `runClientSession`：写 goroutine 是唯一的 `Send()` 调用者，合并 `writeCh` 与每 `<HEARTBEAT_S>` 秒的 `PING` ticker，并检测 PONG 超时；读 goroutine 独占 `Recv()`，处理 `PONG`/`TASK`（只记日志、不执行）。任一 goroutine 结束即取消会话上下文，回收另一 goroutine 后把错误交回重连监督器。

```go
// gRPC双向流骨架.go 第 10/12 段：客户端单会话（读写各一 goroutine + PING/PONG）
// runClientSession：在已建 ClientConn 上打开一条 /c2.C2/Session 并维持到出错或 ctx 取消；
// 输入配置、连接与外层上下文，返回导致会话结束的错误（nil 仅在正常收束时）。
// 关键约束：Send 只由写 goroutine 调用，Recv 只由读 goroutine 调用；PONG 超时按 DeadlineExceeded 触发重连。
func runClientSession(cfg Config, conn *grpc.ClientConn, ctx context.Context, round uint64) error {
	start := time.Now()
	stream, err := newC2Client(conn).Session(ctx)
	if err != nil {
		return err
	}
	remote := fmt.Sprintf("%s:%d", cfg.Host, cfg.Port)
	sessCtx, cancel := context.WithCancel(ctx)
	defer cancel()
	cfg.log("INFO", "session.open", "", "", 0,
		"bidi session opened: "+grpcServicePath+" round="+strconv.FormatUint(round, 10), "", remote, -1, -1)
	writeCh := make(chan Frame, 16)
	var lastPong atomic.Int64
	var watchdog atomic.Bool
	lastPong.Store(time.Now().UnixNano())
	var wg sync.WaitGroup
	wg.Add(2)
	// 写 goroutine：唯一的 stream.Send 调用者，把控制帧与 PING 合并到单发送点
	go func() {
		defer wg.Done()
		ticker := time.NewTicker(time.Duration(cfg.HeartbeatS) * time.Second)
		defer ticker.Stop()
		var pingSeq uint64
		pongWait := time.Duration(cfg.HeartbeatS)*time.Second + 10*time.Second
		for {
			select {
			case <-sessCtx.Done():
				_ = stream.CloseSend() // 通知服务端 EOF，触发其对端正常收束
				return
			case f := <-writeCh:
				if err := stream.Send(&f); err != nil {
					cfg.log("WARN", "frame.send", "", "", 2, "outbound frame send failed",
						"E_NET: "+status.Code(err).String(), remote, len(f.Payload), -1)
					cancel()
					return
				}
			case <-ticker.C: // 应用层心跳：type=PING、seq 单调递增、空 payload
				pingSeq++
				if time.Since(time.Unix(0, lastPong.Load())) > pongWait && pingSeq > 1 {
					cfg.log("WARN", "pong.timeout", "", "", 2, "no PONG within heartbeat window",
						"E_TIMEOUT: pong stalled", remote, -1, -1)
					watchdog.Store(true)
					cancel()
					return
				}
				f := Frame{Seq: pingSeq, Type: frameTypePing}
				if err := stream.Send(&f); err != nil {
					cfg.log("WARN", "frame.send", "", "", 2, "PING send failed",
						"E_NET: "+status.Code(err).String(), remote, 0, -1)
					cancel()
					return
				}
				cfg.log("DEBUG", "frame.send", "", "", 0, "PING sent: seq="+strconv.FormatUint(pingSeq, 10),
					"", remote, 0, -1)
			}
		}
	}()
	// 读 goroutine：唯一的 stream.Recv 调用者；TASK 仅记录长度，不解释执行
	var readErr error
	go func() {
		defer wg.Done()
		for {
			f, err := stream.Recv()
			if err != nil {
				readErr = err
				cancel()
				return
			}
			switch f.Type {
			case frameTypePong:
				lastPong.Store(time.Now().UnixNano())
				cfg.log("INFO", "pong.recv", "", "", 0,
					"PING/PONG matched: seq="+strconv.FormatUint(f.Seq, 10), "", remote, len(f.Payload), -1)
			case frameTypeTask:
				// 仅回一条演示 RESULT，不解析或执行 payload，保持靶场零副作用
				cfg.log("INFO", "frame.recv", "", "", 0, "TASK received (demo, not executed)",
					"", remote, len(f.Payload), -1)
				select {
				case writeCh <- Frame{Seq: f.Seq, Type: frameTypeResult,
					Payload: []byte("lab-result:" + strconv.FormatUint(f.Seq, 10))}:
				case <-sessCtx.Done():
					return
				}
			default:
				cfg.log("WARN", "frame.type_invalid", "", "", 3, "unexpected frame type from server",
					"E_TYPE: "+frameTypeName(f.Type), remote, len(f.Payload), -1)
			}
		}
	}()
	wg.Wait()
	if errors.Is(readErr, io.EOF) {
		cfg.log("INFO", "session.eof", "", "", 0, "server ended stream",
			"", remote, -1, int(time.Since(start).Milliseconds()))
		return io.EOF
	}
	// 看门狗触发的取消须映射为 DeadlineExceeded，才能进入重连而非被当成正常停止
	if watchdog.Load() {
		return status.Error(codes.DeadlineExceeded, "E_TIMEOUT: pong watchdog")
	}
	if readErr != nil {
		return readErr
	}
	// 其他写侧主动取消路径统一按 DeadlineExceeded 触发重连
	return status.Error(codes.DeadlineExceeded, "E_TIMEOUT: client session ended")
}
```
条件：见卡头前提；客户端需完成 TLS 证书校验或显式 `--h2c`，`<HEARTBEAT_S>` ≥10 与服务端策略一致；本段不执行命令、不写载荷文件。
检测/噪声：HTTP/2 keepalive PING 与应用层 `PING/PONG` 同周期出现；服务端下行 `TASK` 后紧随上行 `RESULT`（固定 `lab-result:` 前缀，仅 TLS 终止或 h2c 时可见）。

### 11. gRPC 状态分类、指数退避重连与客户端主循环

本段实现 `statusToExit`（服务端会话错误分类）、`classifyStreamErr`（区分可重试断线与致命错误）与 `runClient`：按 `grpc.NewClient` 配置传输凭据、`WithKeepaliveParams` 与 `ForceCodec`，在 `io.EOF`、`codes.Unavailable(14)`、`codes.DeadlineExceeded(4)` 时按 1s/2s/4s… 指数退避重连（上限 `<MAX_BACKOFF_S>`），退避等待可被 Ctrl+C/SIGTERM 中断。

```go
// gRPC双向流骨架.go 第 11/12 段：gRPC 状态分类、指数退避重连与客户端主循环
// statusToExit：把非 EOF 的 gRPC 状态错误映射为 D02 退出码与短码；供服务端会话记日志与客户端兜底共用。
func statusToExit(err error) (int, string) {
	switch status.Code(err) {
	case codes.Unauthenticated:
		return 4, "E_AUTH"
	case codes.PermissionDenied:
		return 4, "E_PERM"
	case codes.NotFound:
		return 1, "E_NOT_FOUND"
	case codes.InvalidArgument, codes.Unimplemented:
		return 1, "E_ARG"
	case codes.ResourceExhausted:
		return 3, "E_FRAME"
	case codes.DeadlineExceeded:
		return 2, "E_TIMEOUT"
	default: // Unavailable(14)、Internal(13)、Unknown(2)、Canceled(1)
		return 2, "E_NET"
	}
}

// classifyStreamErr：判定断线是否可重试；返回 (退出码, 是否退避重连, 短码说明)。
// 只把 io.EOF、codes.Unavailable(14)、codes.DeadlineExceeded(4) 视为可重试，其余按 D02 直接退出。
func classifyStreamErr(err error) (int, bool, string) {
	if err == nil {
		return 2, true, "E_NET: session ended"
	}
	if errors.Is(err, io.EOF) {
		return 2, true, "E_NET: io.EOF"
	}
	switch status.Code(err) {
	case codes.Unavailable:
		return 2, true, "E_NET: codes.Unavailable(14)"
	case codes.DeadlineExceeded:
		return 2, true, "E_TIMEOUT: codes.DeadlineExceeded(4)"
	default:
		code, short := statusToExit(err)
		return code, false, short + ": " + status.Code(err).String()
	}
}

// runClient：客户端监督循环；输入 Config，返回 0（正常停止）或 D02 致命退出码 1–4。
// grpc.NewClient 不立即建连，传输与凭据错误在 Session(ctx) 中以 codes.Unavailable 暴露并进入退避。
func runClient(cfg Config) int {
	creds, code, short := clientCredentials(cfg)
	if code != 0 {
		cfg.log("ERROR", "fatal", "", "", code, "client credentials rejected", short, "", -1, -1)
		return code
	}
	addr := fmt.Sprintf("%s:%d", cfg.Host, cfg.Port)
	if cfg.H2C {
		cfg.log("WARN", "config.loaded", "", "", 0,
			"h2c cleartext enabled (isolated lab only)", "", addr, -1, -1)
	}
	conn, err := grpc.NewClient(addr,
		grpc.WithTransportCredentials(creds),
		grpc.WithKeepaliveParams(clientKeepalive(cfg)),
		grpc.WithDefaultCallOptions(grpc.ForceCodec(frameCodec{maxFrame: cfg.MaxFrame})))
	if err != nil {
		cfg.log("ERROR", "fatal", "", "", 2, "grpc.NewClient failed", "E_NET: "+err.Error(), addr, -1, -1)
		return 2
	}
	defer conn.Close()
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	backoff := time.Second
	capBackoff := time.Duration(cfg.MaxBackoffS) * time.Second
	var round uint64
	// 主循环：每轮打开一条双向流，出错按指数退避重连，直到停止信号或 --max-rounds 上限
	for ctx.Err() == nil && (cfg.MaxRounds == 0 || int(round) < cfg.MaxRounds) {
		round++
		err := runClientSession(cfg, conn, ctx, round)
		if ctx.Err() != nil {
			break
		}
		exit, retry, desc := classifyStreamErr(err)
		if !retry {
			cfg.log("ERROR", "fatal", "", "", exit, "client aborted", desc, addr, -1, -1)
			return exit
		}
		if cfg.MaxRounds > 0 && int(round) >= cfg.MaxRounds {
			cfg.log("ERROR", "fatal", "", "", 2, "max-rounds reached after retryable disconnect",
				desc, addr, -1, -1)
			return 2
		}
		cfg.log("WARN", "reconnect.backoff", "", "", 2,
			desc+": reconnect in "+backoff.String(), desc, addr, -1, -1)
		timer := time.NewTimer(backoff)
		select {
		case <-ctx.Done():
			timer.Stop()
		case <-timer.C: // 等待结束才翻倍，保证首次退避为 1s、上限 <MAX_BACKOFF_S>
		}
		backoff *= 2
		if backoff > capBackoff {
			backoff = capBackoff
		}
	}
	cfg.log("INFO", "client.stop", "", "", 0, "client stopped cleanly", "", addr, -1, -1)
	return 0
}
```
条件：见卡头前提；`<MAX_BACKOFF_S>` 决定退避上限，服务端必须长期可达以观察 `codes.Unavailable(14)` 与 `DeadlineExceeded(4)` 两类 trailers。
检测/噪声：重连时在 Zeek `conn.log`/`ssl.log` 产生固定间隔增长的短连接与重复 TLS 握手；`grpc-status: 14`（Unavailable）或 `4`（DeadlineExceeded）出现在 gRPC trailers；`reconnect.backoff` 记录退避时长与状态名。

### 12. 只读自检与 main 入口

本段提供 `selfTest` 与 `main`：`--selftest` 只按角色核对配置合并结果与对应证书文件的存在/可读性，不监听、不建连、不写盘、不打印私钥；`main` 统一先合并配置，再分派 `--selftest`、`runServer` 或 `runClient`。

```go
// gRPC双向流骨架.go 第 12/12 段：只读自检与 main 入口
// selfTest：只读校验合并结果与角色所需证书文件可读性；输入 Config，返回 0 或 D02 退出码 1/4。
// 不解析私钥内容、不建立网络连接、不绑定端口、不写文件；证书链与 SAN 的正式校验发生在握手阶段。
func selfTest(cfg Config) int {
	checks := []string{}
	// TLS 模式按角色检查对应证书路径；h2c 模式不做证书检查
	if !cfg.H2C {
		if cfg.Role == "server" {
			checks = []string{cfg.TLSCert, cfg.TLSKey}
		} else {
			checks = []string{cfg.TLSCA}
		}
	}
	for _, p := range checks {
		f, err := os.Open(p)
		if err != nil {
			code, short := 1, "E_ARG"
			if os.IsPermission(err) {
				code, short = 4, "E_PERM"
			}
			cfg.log("ERROR", "fatal", "", "", code, "selftest certificate check failed",
				short+": "+p, "", -1, -1)
			return code
		}
		_ = f.Close()
	}
	mode := "tls"
	if cfg.H2C {
		mode = "h2c"
	}
	fmt.Printf("selftest ok: role=%s target=%s:%d mode=%s heartbeat_s=%d max_backoff_s=%d max_frame=%d log_level=%s no_network=1\n",
		cfg.Role, cfg.Host, cfg.Port, mode, cfg.HeartbeatS, cfg.MaxBackoffS, cfg.MaxFrame, cfg.LogLevel)
	cfg.log("INFO", "selftest.ok", "", "", 0, "config merged and validated; no listen or dial",
		"", fmt.Sprintf("%s:%d", cfg.Host, cfg.Port), -1, -1)
	return 0
}

// main：程序入口；先完成四层配置合并，再按 --selftest / --role 分派，返回 D02 退出码 0–4。
// 配置被拒绝时把日志阈值临时降到 DEBUG，确保 fatal 行一定会输出；不打印配置原文与密钥。
func main() {
	cfg, code, short := resolveCfg()
	if code != 0 {
		cfg.LogLevel = "DEBUG"
		cfg.log("ERROR", "fatal", "", "", code, "configuration rejected", short, "", -1, -1)
		os.Exit(code)
	}
	if cfg.Selftest {
		os.Exit(selfTest(cfg))
	}
	os.Exit(roleOf(cfg))
}
```
条件：见卡头前提；`--selftest` 为纯只读路径，可在无证书、无监听端口的机器上核对配置，但 TLS 模式会按角色检查证书路径是否存在。
检测/噪声：无独立网络行为；`selftest.ok` 与 stdout 摘要只记合并后的模式、端口与数值，不写私钥、载荷或真实地址。

## 预期行为与失败分支

正常链路：两端完成四层配置合并与校验 → 服务端加载测试证书（`grpc.Creds(credentials.NewTLS(cfg))`）或显式 h2c 明文凭据，在 `<C2_HOST>:<C2_PORT>` 注册 `c2.C2/Session` 并监听 → 客户端 `grpc.NewClient` 配 `WithTransportCredentials`、`WithKeepaliveParams(Time: <HEARTBEAT_S>, Timeout: 10s, PermitWithoutStream: true)` 与 `ForceCodec`，`Session(ctx)` 打开双向流 → 读写各一 goroutine：每 `<HEARTBEAT_S>` 秒 client 发 `type=PING`、server 回同 `seq` 的 `type=PONG`，同时 server 按同周期下发描述性 `TASK`、client 回 `RESULT`；server 的 `stream.Recv()` 唯一收帧、结果入发送队列、唯一发送 goroutine 调用 `stream.Send()`。连接异常出现 `io.EOF`、`codes.Unavailable(14)`、`DeadlineExceeded(4)` 时按 1s/2s/4s… 指数退避（上限 `<MAX_BACKOFF_S>`）重连。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `-h`/`--help` | 打印用法后退出，不解析配置、不监听、不建连 | 0 | `E_OK` |
| `--selftest` | 只读合并配置、按角色检查证书路径可读性，stdout 输出摘要；不监听、不建连、不写盘 | 0 | `E_OK`（`selftest.ok`） |
| 正常 TLS 双向流 | ALPN=h2、证书链与 `ServerName=<C2_HOST>` 校验通过；`PING/PONG` 与 `TASK/RESULT` 正常往返 | 运行中；停止时 0 | `session.open`、`pong.recv`、`server.stop` / `client.stop` |
| 显式 `--h2c` | 两端使用 `insecure.NewCredentials()` 明文 HTTP/2 prior-knowledge，记录 WARN；仅限内网靶场 | 运行中 | `config.loaded`（`mode=h2c`） |
| 未知参数、缺值、`--role` 非法、数值越界、格式非法 | 启动前拒绝，不建连 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或不可读 | 不继续合并；拒绝访问归 4 | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB | 文件层拒绝 | 3 | `E_JSON` |
| JSON 字段类型不符（数字写成字符串等） | 合并层拒绝 | 3 | `E_VERIFY` |
| `<TLS_CERT>`/`<TLS_KEY>`/`<TLS_CA>` 缺失、PEM 错误、密钥对不匹配 | 凭据装载失败，不监听/不建连 | 1 或 3 | `E_ARG` / `E_VERIFY` |
| 证书文件读取或端口绑定被拒 | 权限错误 | 4 | `E_PERM` |
| 客户端 `<HEARTBEAT_S>` < 10 | 服务端 `EnforcementPolicy.MinTime=10s` 触发 GOAWAY `too_many_pings`，客户端按 `Unavailable(14)` 反复退避；`resolveCfg` 在启动前已拒绝该值 | 1（启动前）或退避循环 | `E_ARG` / `E_NET`（`reconnect.backoff`） |
| 证书不受 `<TLS_CA>` 信任或 SAN 与 `<C2_HOST>` 不符 | gRPC 握手失败，按 `codes.Unavailable(14)` 退避重连，不跳过校验 | 达到 `--max-rounds` 时 2 | `E_NET`（`reconnect.backoff`） |
| `io.EOF`、`codes.Unavailable(14)`、`codes.DeadlineExceeded(4)` | 客户端按 1s/2s/4s… 上限 `<MAX_BACKOFF_S>` 退避重连；服务端记录 `session.eof`/`session.err` | 达到 `--max-rounds` 时 2 | `E_NET` / `E_TIMEOUT`（`reconnect.backoff`） |
| PONG 超过 `<HEARTBEAT_S> + 10s` 未回 | 写 goroutine 置看门狗并取消会话，按 `DeadlineExceeded(4)` 进入退避 | 达到 `--max-rounds` 时 2 | `E_TIMEOUT`（`pong.timeout`） |
| protobuf 帧超 `<MAX_FRAME>` 或 `codes.ResourceExhausted` | 解码报 `E_FRAME`；gRPC 消息上限返回 `codes.ResourceExhausted`，不重试直接退出 | 3 | `E_FRAME`（`fatal`） |
| 未知 `type`（含 0）或非法 protobuf 线格式 | 解码报 `E_TYPE` / `E_FRAME`，按 gRPC 内部错误结束流 | 2 或 3 | `E_TYPE` / `E_FRAME` |
| `codes.Unauthenticated(16)` / `codes.PermissionDenied(7)` | 致命退出，不退避（本骨架未实现拦截器鉴权，仅保留状态映射） | 4 | `E_AUTH` / `E_PERM`（`fatal`） |
| Ctrl+C / SIGINT / SIGTERM | 客户端取消会话并写 `client.stop`；服务端 `GracefulStop`（5s 超时强制 `Stop`）写 `server.stop` | 0 | `E_OK` |

与 D03/D04 的对齐与保留差异：

- **帧结构**：本卡按清单行使用 `proto3` 的 `Frame { uint64 seq; uint32 type; bytes payload; }`，`type` 取 `TASK/RESULT/PING/PONG`，与 D03 的 JSON 信封（`v`/`sid`/`tid`/`seq`/`total`/`enc`/`ts`/`data`）不同；长度前缀由 gRPC 自身 5 字节（1 字节压缩标志 + 4 字节大端长度）承担，不另加 D03 的自定义长度前缀。退出码、短码、日志字段与脱敏规则仍按 D02。
- **接口路径**：固定 `:path=/c2.C2/Session`，不走 D04 的 `/register`、`/poll`、`/result`，也没有会话注册与任务租约；`seq` 只用于 `PING/PONG` 与演示 `TASK/RESULT` 配对，不是 D03 分片序号。
- **鉴权与载荷**：本骨架不含 `<AUTH_TOKEN>` 拦截器、命令执行与载荷读写；`payload` 仅是 `lab-task:<seq>` 与 `lab-result:<seq>` 描述文本。需要生产化鉴权时应在 gRPC unary/stream interceptor 中注入，不改 proto 字段。

## 对应检测观测

以下为写卡时按库内检测映射、Zeek/Sysmon 字段文档与 gRPC/HTTP2 协议规范整理的观测点；本卡未在真实网络、代理或 EDR 下采集，精确阈值与成品规则需在隔离靶场核对，未入库的条目写「写卡时回填」。

- **HTTP/2 长连接与固定 gRPC path**：每条会话是单个 TCP/TLS 连接上的一条 HTTP/2 双向流，请求伪头固定为 `:method: POST`、`:path: /c2.C2/Session`、`:scheme: https`（h2c 为 `http`）、`:authority: <C2_HOST>:<C2_PORT>`，常规头含 `content-type: application/grpc`（或 `application/grpc+proto`）、`te: trailers`、`user-agent: grpc-go/1.6x`。连接持续时间长、DATA 帧双向小包交替，且无 HTTP/1.1 请求行；代理或 Zeek HTTP/2 解析可见同一 `:path` 长时间不结束，形成稳定弱指标。库内字段口径见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) §2.2、§3.3、§3.4 与 [Zeek HTTP 请求响应字段](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)、[Zeek 连接方向与计数](../../../Zeek日志/Zeek连接方向与计数/说明.md)。
- **ALPN=h2、TLS 指纹与自签证书链**：TLS 模式 ClientHello/EncryptedExtensions 协商 `ALPN=h2`，Zeek `ssl.log` 可见 `server_name`（`<C2_HOST>`）、`next_protocol`/`alpn`（字段名随 Zeek 版本）、`issuer`/`subject`（自建测试 CA）与 `ja3`/`ja4`（需启用对应插件）；非浏览器 Go `crypto/tls` 指纹与浏览器 h2 流量差异明显。自签 CA 与非标准端口上的 h2 组合是靶场侧强线索，但不能单独判定恶意，需结合进程与目的资产白名单。见 [检测映射](../../C2流量与协议特征/检测映射.md) §2.3 TLS 指纹（JA3/JA4）与 §3.4 Zeek 字段落地。
- **gRPC 状态 trailers**：正常收束在末尾 HTTP/2 HEADERS 帧携带 `grpc-status: 0`；断线与重连可见 `grpc-status: 14`（`Unavailable`）、`4`（`DeadlineExceeded`），服务端拒绝 keepalive 过快时下发 GOAWAY 错误码 `ENHANCE_YOUR_CALM` 与 `too_many_pings` 调试数据；`grpc-message` 可含短状态文本。代理（Envoy/nginx gRPC 日志）通常直接记录 `grpc_status`，Suricata/Zeek 需抓包或扩展脚本才能解析 trailers，对应字段落地**写卡时回填**。
- **keepalive PING 周期**：客户端 `WithKeepaliveParams(Time: <HEARTBEAT_S>, Timeout: 10s, PermitWithoutStream: true)` 即使无应用帧也按 `<HEARTBEAT_S>` 发 HTTP/2 PING 帧并要求 PONG，可在 Wireshark `http2` 解码、nginx/Envoy HTTP/2 调试日志或 `conn.log` 的定时小包中观测；应用层 `type=PING`/`PONG` 是 protobuf 帧（外层同样有 5 字节前缀），仅在 TLS 终止或 h2c 明文采集点可见，两者同周期出现时可与普通浏览器 h2 连接区分。精确 PING 周期阈值与告警规则**写卡时回填**。
- **Zeek 与代理日志**：`conn.log` 记录 `id.orig_h`/`id.resp_h`/`id.resp_p`、`duration`、`orig_bytes`/`resp_bytes`、`orig_pkts`/`resp_pkts`、`service`（非标端口常被标为 `ssl` 或 `http`）；`ssl.log` 关联 `uid` 给出 ALPN 与证书；h2c 或解密代理下 `http.log` 记 `uri=/c2.C2/Session`、`user_agent=grpc-go/...`。Zeek 默认不解析 protobuf 消息体，`Frame.seq/type/payload` 需自定义脚本或代理访问日志，**写卡时回填**。用 `uid` 跨日志关联的方法见 [用 Zeek uid 回查同一连接的 DNS 事务](../../../DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md)。
- **主机侧 Sysmon 与网络遥测**：客户端/服务端进程建立连接时 Sysmon 事件 ID 3（NetworkConnect，默认禁用，需按目标端口或映像选择性开启）记录 `Image`、`ProcessGuid`、`ProcessId`、`Protocol`、`DestinationIp`、`DestinationPort`；`<C2_HOST>` 为域名时 Sysmon 事件 ID 22（DnsQuery）记录 `QueryName`、`QueryResults`、`Image`；事件 ID 1（ProcessCreate）与 7（ImageLoad）可关联 Go 可执行文件。Windows 防火墙/ETW `Microsoft-Windows-Kernel-Network` 可补充 UDP/TCP 计数。字段说明见 [Sysmon 事件（Microsoft Learn）](https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)；狩猎方法见 [威胁狩猎 README](../../../../检测响应/威胁狩猎/README.md)。
- **ATT&CK 与库内映射回填**：`T1071.001`（Application Layer Protocol: Web Protocols，命令与控制战术，<https://attack.mitre.org/techniques/T1071/001/>，2026-12-22 核对）对应本卡基于 HTTP/2 的 Web 协议控制通道；TLS 模式另关联 `T1573.002`（Encrypted Channel: Symmetric Cryptography / TLS，<https://attack.mitre.org/techniques/T1573.002/>）。库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；针对 `/c2.C2/Session` 与 `grpc-status` 的成品检测规则、规则名与阈值**写卡时回填**。

## 清理与回滚

- 停止进程：客户端前台按 Ctrl+C/SIGTERM，会话上下文取消并写 `client.stop`，退出 0；服务端按 Ctrl+C/SIGTERM 触发 `GracefulStop`（5s 超时强制 `Stop`）并写 `server.stop`。确认无残留：`ps`/`tasklist` 检查自建 `gRPC双向流骨架` 进程，不触碰系统进程；必要时结束隔离靶场中本次自建进程。
- 删除编译产物与临时文件：`gRPC双向流骨架.bin`、重定向的 `stderr` 日志、临时 `cskf.json`、由 `c2Proto` 落盘生成的 `c2.proto` 与 `protoc` 生成的 `*.pb.go`（如曾生成）；确认仓库与工作目录只剩本卡 Markdown。
- 清理测试证书与信任：删除临时 `certs/ca.crt`、`certs/server.crt`、`certs/server.key`（私钥权限 0600，不提交、不写日志或抓包归档）；若曾把 `<TLS_CA>` 导入当前用户信任库，按导入时记录的指纹删除该项并复验信任列表恢复原状。
- 清除环境变量：Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_C2_HOST CSKF_C2_PORT CSKF_HEARTBEAT_S CSKF_MAX_BACKOFF_S CSKF_MAX_FRAME CSKF_TLS_CERT CSKF_TLS_KEY CSKF_TLS_CA`；PowerShell `Remove-Item Env:CSKF_*`。若为采集临时开启 Zeek/Sysmon/代理 gRPC 日志或防火墙放行规则，用测试前备份恢复并停止自建采集会话、删除 `.etl`/`.evtx`/`.pcap` 副本。
- 复验：对 `<C2_HOST>:<C2_PORT>` 发起连接应被拒绝（服务端已停止），端口不再处于监听状态；`go vet gRPC双向流骨架.go` 通过；新开普通会话中不存在 `CSKF_*` 环境变量；库内相对链接逐条可打开。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 字段、退出码 0–4 与短码。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）、[server/API契约.md](../server/API契约.md)（R-C2X-D04）：与本卡 proto 帧结构的差异对照基线。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 `transport/` 用途。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Zeek HTTP 请求响应字段](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)、[Zeek 连接方向与计数](../../../Zeek日志/Zeek连接方向与计数/说明.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../../DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[威胁狩猎 README](../../../../检测响应/威胁狩猎/README.md)：检测观测与清理衔接资料，仅作相对链接，未复制其内容。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-59 需求行与完成标准。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| gRPC-Go Documentation（pkg.go.dev） | <https://pkg.go.dev/google.golang.org/grpc> | `grpc.NewClient`、`grpc.NewServer`、`grpc.Creds`、`grpc.ForceCodec`、`grpc.ServiceDesc`、`grpc.ClientConn.NewStream` |
| gRPC-Go Keepalive 参数与执行策略 | <https://pkg.go.dev/google.golang.org/grpc/keepalive> | `ClientParameters{Time, Timeout, PermitWithoutStream}`、`EnforcementPolicy{MinTime, PermitWithoutStream}` 与 10s 最小间隔 |
| gRPC-Go Credentials | <https://pkg.go.dev/google.golang.org/grpc/credentials>、<https://pkg.go.dev/google.golang.org/grpc/credentials/insecure> | `credentials.NewTLS(cfg)` 的 ALPN=h2 默认行为、`insecure.NewCredentials()` 明文 h2c 语义 |
| gRPC-Go Status Codes | <https://pkg.go.dev/google.golang.org/grpc/codes> | `DeadlineExceeded=4`、`Unavailable=14`、`ResourceExhausted=8`、`Unauthenticated=16` |
| Protocol Buffers Go API（protowire） | <https://pkg.go.dev/google.golang.org/protobuf/encoding/protowire> | `AppendTag`/`AppendVarint`/`AppendBytes`、`ConsumeTag`/`ConsumeVarint`/`ConsumeBytes`/`ConsumeFieldValue` |
| gRPC over HTTP/2 协议规范 | <https://github.com/grpc/grpc/blob/master/doc/PROTOCOL-HTTP2.md> | 5 字节 Length-Prefixed-Message（1 字节压缩标志 + 4 字节大端长度）、`:path`、状态 trailers `grpc-status`/`grpc-message` |
| RFC 9113（HTTP/2） | <https://www.rfc-editor.org/rfc/rfc9113.html> | HTTP/2 帧、PING 帧与 GOAWAY 错误码（含 `ENHANCE_YOUR_CALM`） |
| RFC 7301（ALPN） | <https://www.rfc-editor.org/rfc/rfc7301.html> | TLS 应用层协议协商（`h2`） |
| Microsoft Learn：Sysmon 事件 / Sysinternals Sysmon | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events>、<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 ID 1、3（NetworkConnect，默认禁用）、7、22（DnsQuery）字段 |
| MITRE ATT&CK：T1071.001、T1573.002 | <https://attack.mitre.org/techniques/T1071/001/> 、<https://attack.mitre.org/techniques/T1573.002/> | Application Layer Protocol: Web Protocols；Encrypted Channel |

### 许可

本卡正文与 Go 单文件源码为项目补写原创内容，采用 MIT 许可，取得日期 2026-12-22。gRPC、Protocol Buffers、Go、Microsoft、IETF、MITRE 与 Zeek 的文档、协议标准、名称与编号归各自发布方所有，仅作出处标注，未复制其正文或代码；`google.golang.org/grpc`、`google.golang.org/protobuf` 等第三方依赖按其原许可（Apache-2.0 / BSD-3-Clause）使用。示例中的 `127.0.0.1`、端口、证书路径、`lab-task:`/`lab-result:` 文本与日志时间戳均为虚构测试值；文中不含真实 C2 地址、凭据、令牌与密钥，本卡未编译、未运行、未采集实测事件。
