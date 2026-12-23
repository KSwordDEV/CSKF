# DNS 权威服务端与 TXT/A 记录编解码（R-C2X-61）
语言/运行时：Go 1.21+（单文件 `main` 包） ｜ 平台与架构：Linux/Windows x64（仅本地回环或授权隔离靶场自建权威域） ｜ 依赖与版本：`github.com/miekg/dns` v1.1.x（DNS 报文与服务端）、Go 标准库 `encoding/base32`/`encoding/json`/`net`/`sync/atomic` ｜ 前提与权限：靶场自建权威域且能把 `<seq>.<session>.<DNS_DOMAIN>` 解析到本服务；绑定 `<DNS_BIND_IP>:53` 需 root/Administrator（非特权靶场可改 `--dns-port 5353` 并在本机解析器指向该端口）；UDP/TCP 53 入站可达 ｜ 动作：`dns.Server{Addr: "<DNS_BIND_IP>:53", Net: "udp", Handler: dns.HandlerFunc(handle)}` + 独立 `Net: "tcp"` 实例 → `handle` 解析 `q.Name` 为 `<seq>.<session>.<DNS_DOMAIN>` → 按 qtype 分支：TXT 以 base32 无填充分片承载下行任务（单 character-string ≤255 字节、多串按序拼接、总长 ≤`<MAX_TXT_BYTES>`），A/AAAA 以 4/16 字节 IPv4/IPv6 承载上行分片 → 全部 RR 固定 TTL `<DNS_TTL>` 秒 → UDP 应答超 512 字节（无 EDNS0）或超 `<MAX_UDP_DNS>` 时置 `TC=1` 引导客户端改走 TCP → 重复 `(session, seq, qtype)` 直接回缓存应答 → 未知子域回 NXDOMAIN 并计数 ｜ 占位符：`<DNS_DOMAIN>`、`<DNS_BIND_IP>`、`<PORT>`、`<DNS_TTL>`、`<MAX_TXT_BYTES>`、`<MAX_UDP_DNS>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-61 的完整可构建 Go 单文件实现，源文件保存为 `DNS权威服务端编解码.go`（UTF-8 无 BOM）。程序在隔离靶场内实现 DNS 权威服务端的**记录编解码与应答策略**：把内存中的演示任务编码为 base32 无填充 TXT 分片下发，把演示上行分片编码为 4 字节 IPv4（A）与 16 字节 IPv6（AAAA）返回，并用固定低 TTL、TC 截断、重复 seq 缓存与 NXDOMAIN 计数复现 DNS 通道在解析器与权威日志中的可观测形态，供防守方对照检测观测。

边界：仅用于本机回环或已授权的隔离靶场自建权威域，默认 `<DNS_DOMAIN>` 为保留测试域 `lab.test`、`<DNS_BIND_IP>` 为 `127.0.0.1`，不写真实域名、公网 IP、密钥、令牌或外部服务地址；**不递归转发、不查询上游解析器、不执行命令、不写载荷文件、不建立对外连接**。任务与上行分片由 `--task-file`/`--upstream-file` 从本地只读注入或由内置确定性演示字节生成；客户端把上行数据编码进查询名标签的做法见 [R-C2X-04 Sliver DNS 标签编码与分片](../sliver/DNS标签编码与分片.md)，本卡只负责权威侧编解码与应答，不含客户端植入体。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。检测观测对照 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.1 节与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **UDP/TCP 双实例与同一 handler**：`dns.Server{Addr: net.JoinHostPort(bindIP, port), Net: "udp", Handler: dns.HandlerFunc(handle)}` 与 `Net: "tcp"` 是两个独立 `dns.Server`，共享同一个 `handle` 与内存状态；两者分别用 `NotifyStartedFunc` 确认启动成功后再进入服务循环，收到 SIGINT/SIGTERM 时逐个 `Shutdown()`。TCP 实例不可省：UDP 超长应答置 `TC=1` 后，客户端必须能改走 TCP 取得完整 TXT 串。
2. **查询名文法与 NXDOMAIN**：`q.Name` 先转小写并补尾点，再剥离 `.+<DNS_DOMAIN>` 后缀，剩余部分必须恰好是 2 个标签 `<seq>.<session>`；`<seq>` 为 1–10 位十进制 `uint32`，`<session>` 为 D02 规定的 16 位小写十六进制 `^[0-9a-f]{16}$`。任何后缀不符、标签数不等于 2、字符集或长度不符都归为未知子域，回 `RcodeNameError`（NXDOMAIN）、`Authoritative=true` 并递增 `nxdomain_total`；不回 SOA 记录以免解析器应用长负缓存。
3. **TXT base32 无填充与 255 字节分片**：按 RFC 4648 的 `base32.StdEncoding.WithPadding(base32.NoPadding)` 编码整段任务字节（字母表 `A–Z2–7`、无 `=` 填充），再按 **255 字节**切成一个 `dns.TXT.Txt []string` 中的多个元素；RFC 1035 的 255 字节上限是**单个 character-string**，不是整条 RR，客户端按串在数组中的顺序直接拼接后做 base32 解码。编码后总长必须 ≤`<MAX_TXT_BYTES>`，超限记 `E_FRAME` 并回 `SERVFAIL`，不截断任务内容以免客户端重组出错误载荷。
4. **A/AAAA 上行分片与合成地址**：A 应答 `dns.A.A` 存 4 字节 IPv4，AAAA 应答 `dns.AAAA.AAAA` 存 16 字节 IPv6，分别承载同一个上行演示分片序列的 4 字节与 16 字节视图。这 4/16 字节是原始载荷字节（可能碰巧落入保留或公网地址段），**仅作靶场编解码演示，绝不能由客户端据此发起连接**；真实客户端把上行数据编码进查询名的实现见 R-C2X-04。所有 A/AAAA RR 的 `Hdr.Ttl` 同样固定 `<DNS_TTL>`。
5. **固定 TTL 防缓存**：每条应答 RR 的 `Ttl` 均写 `<DNS_TTL>`（默认 60 秒），使解析器在窗口过期后重新回到权威侧，从而让任务分片与上行分片随 seq 连续变化；同时 `RecursionAvailable=false`，权威应答只覆盖自建 `<DNS_DOMAIN>` 后缀。TTL 过低与固定值本身是检测特征，见「对应检测观测」。
6. **UDP 截断与 TC=1**：`miekg/dns` 不会自动截断长应答，必须手工判断。无 EDNS0 时 UDP 上限为 512 字节（RFC 1035）；带 EDNS0（`m.IsEdns0()`）时取 `min(opt.UDPSize(), <MAX_UDP_DNS>)`，无 EDNS0 时同样受 `<MAX_UDP_DNS>` 约束。用 `m.Pack()` 的实际报文长度比较（不要用 `m.Len()`，名称压缩可能使其偏差），超限时置 `m.Truncated = true` 并清空 `m.Answer` 再重新打包，客户端据此改走 TCP；TCP 应答不受 512 限制。截断应答**不进重传缓存**。
7. **重复 seq 重传缓存**：缓存键为 `(session, seq, qtype)`，值为构造好的 `dns.Msg` 与不超过 `<DNS_TTL>` 的过期时间，容量上限 4096 条并先淘汰过期项。命中时 `Copy()` 后**必须把 `Id` 改写为当前请求的 `req.Id`**（DNS 事务 ID 由客户端随机生成，直接回缓存原 ID 会被解析器丢弃）；TC 响应与 NXDOMAIN 不缓存。缓存保证重传时同一 seq 返回完全一致的分片字节，避免上行重组错位。
8. **错误码与计数**：帧超限（TXT 超过 `<MAX_TXT_BYTES>`）记 `E_FRAME`（`rc=3`）并回 `SERVFAIL`；端口绑定被拒按 `E_PERM`（退出 4）处理，其余绑定/服务异常按 `E_NET`（退出 2）；`query_total`、`txt_total`、`a_total`、`aaaa_total`、`cache_hit_total`、`truncated_total`、`nxdomain_total`、`frame_err_total` 用原子计数器在关停时汇总输出。

## 配置、占位符与日志

占位符按 D02 第 2 节四层注入：`命令行参数 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏`。`<DNS_DOMAIN>` 对应 D02 `<DOMAIN>`、`<DNS_BIND_IP>` 对应 D02 `<LISTEN_HOST>`（本卡收紧为 IP 字面量）、`<PORT>` 沿用 D02 `<PORT>` 但 DNS 默认改为 53；`<DNS_TTL>`、`<MAX_TXT_BYTES>`、`<MAX_UDP_DNS>` 为本卡 DNS 专用参数，按 D02 第 7.2 节登记后沿用同一四层命名规则。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与取值范围 |
| --- | --- | --- | --- | --- | --- | --- |
| `<DNS_DOMAIN>` | host，`lab.test`（D02 `<DOMAIN>`） | `domain` | `CSKF_DOMAIN` | `CSKF_DOMAIN_DEFAULT` | `--dns-domain` | 权威域后缀；小写 FQDN ≤253 字符，`[a-z0-9.-]`，各段不以 `-` 开头/结尾 |
| `<DNS_BIND_IP>` | ip，`127.0.0.1`（D02 `<LISTEN_HOST>`） | `listen_host` | `CSKF_LISTEN_HOST` | `CSKF_LISTEN_HOST_DEFAULT` | `--dns-bind-ip` | UDP/TCP 监听 IP 字面量；仅回环或隔离网段 |
| `<PORT>` | uint16，`53`（D02 `<PORT>`，DNS 默认覆写） | `port` | `CSKF_PORT` | `CSKF_PORT_DEFAULT` | `--dns-port` | 1–65535；特权端口 53 需 root/Administrator，非特权靶场用 5353 |
| `<DNS_TTL>` | uint32，`60` | `dns_ttl` | `CSKF_DNS_TTL` | `CSKF_DNS_TTL_DEFAULT` | `--dns-ttl` | 1–3600 秒；全部应答 RR 固定 TTL，防解析器长缓存 |
| `<MAX_TXT_BYTES>` | uint32，`1024` | `max_txt_bytes` | `CSKF_MAX_TXT_BYTES` | `CSKF_MAX_TXT_BYTES_DEFAULT` | `--max-txt-bytes` | 64–4096 字节；单条 TXT 编码串总长上限，超限回 `SERVFAIL`/`E_FRAME` |
| `<MAX_UDP_DNS>` | uint32，`512` | `max_udp_dns` | `CSKF_MAX_UDP_DNS` | `CSKF_MAX_UDP_DNS_DEFAULT` | `--max-udp-dns` | 512–4096 字节；UDP 应答上限，超限置 `TC=1` |
| `<CONFIG_FILE>` | path，`./cskf.json`（D02 入口） | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON；≤1 MiB，UTF-8 无 BOM，顶层对象，禁止重复键 |
| `<LOG_LEVEL>` | enum，`INFO`（D02） | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于该级别不写 |

本卡自有命令行专有选项：`--task-file <path>`（本地只读任务字节文件，≤1 MiB，替代内置确定性演示任务）、`--upstream-file <path>`（本地只读上行分片字节文件，≤1 MiB）、`--selftest`（只读配置合并与编解码往返校验，不绑定端口、不发网络包）、`--help`。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，不含真实地址与凭据）：

```json
{
  "domain": "lab.test",
  "listen_host": "127.0.0.1",
  "port": 53,
  "dns_ttl": 60,
  "max_txt_bytes": 1024,
  "max_udp_dns": 512,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时工作目录使用；显式 `--config` 路径不存在或不可读退出 1（`E_ARG`，权限拒绝退出 4），默认路径不存在跳过文件层；JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`），字段类型不符退出 3（`E_VERIFY`），数值越界或域名/IP 非法退出 1（`E_ARG`）。
检测/噪声：读取配置文件不产生目标侧网络行为；`config.loaded` 只记合并后的域、监听地址与上限，不打印配置原文、任务字节或上行分片；落盘时 Sysmon 11（FileCreate）仅在创建/写入时留记录，配置文件不入库。

`stderr` 输出 D02 第 4 节 JSON Lines（UTF-8 无 BOM、单条 ≤4 KiB、不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `dns-authoritative`）、`event`、`session_id`（16 位小写十六进制或 `""`）、`task_id`（本卡无任务 ID，恒 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`（`E_*` 短码加原因）、`remote_addr`（`IP:端口`）、`bytes`（本次应答载荷字节数）、`duration_ms`。事件名：`config.loaded`、`selftest.ok`、`server.start`、`dns.txt`、`dns.a`、`dns.aaaa`、`dns.cache.hit`、`dns.truncated`、`dns.nxdomain`、`dns.frame`、`dns.error`、`stats.snapshot`、`server.stop`、`fatal`。

一条虚构的成功流程日志示例（时间戳、会话 ID 与端口为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"dns-authoritative","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: domain=lab.test listen=127.0.0.1:53 ttl=60"}
{"ts":"2026-12-23T08:00:00.300Z","level":"INFO","component":"dns-authoritative","event":"dns.txt","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"answer built: seq=3 qtype=16","remote_addr":"127.0.0.1:54321","bytes":749,"duration_ms":1}
{"ts":"2026-12-23T08:00:00.412Z","level":"WARN","component":"dns-authoritative","event":"dns.truncated","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"UDP answer over limit; TC=1 set","remote_addr":"127.0.0.1:54321","bytes":12,"duration_ms":1}
{"ts":"2026-12-23T08:00:00.455Z","level":"INFO","component":"dns-authoritative","event":"dns.cache.hit","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"duplicate seq served from cache: seq=3 qtype=TXT","remote_addr":"127.0.0.1:54321","bytes":960}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；日志按 D02 第 4.3 节脱敏，不写任务与上行分片原文，可用 `jq -c .` 逐行校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；`dns.truncated`/`dns.nxdomain` 的 `WARN` 级事件对应下文可观测行为，`msg` 只含阶段、长度与短码。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 编解码与配置校验通过；UDP/TCP 双实例收到 SIGINT/SIGTERM 后完成关停与统计输出 |
| 1 | `E_ARG` | 未知参数或缺值；显式 `--config` 不存在或不可读；`<DNS_DOMAIN>`/`<DNS_BIND_IP>`/`<PORT>`/`<DNS_TTL>`/`<MAX_TXT_BYTES>`/`<MAX_UDP_DNS>`/`<LOG_LEVEL>` 校验失败；`--task-file`/`--upstream-file` 为空、超限或不可读 |
| 2 | `E_NET` / `E_INTERNAL` | 非权限类绑定失败（端口占用、地址不可分配）或 `ActivateAndServe` 异常退出；`w.WriteMsg` 写回失败 |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象或超 1 MiB（`E_JSON`）；JSON 字段类型不符或自检编解码往返不一致（`E_VERIFY`）；TXT 编码总长超过 `<MAX_TXT_BYTES>`（`E_FRAME`，DNS 层 `SERVFAIL`） |
| 4 | `E_PERM` | 绑定 53 端口被拒（无 root/Administrator）；配置文件或载荷文件读取被拒 |

构建：`go build -o DNS权威服务端编解码 DNS权威服务端编解码.go`（Go 1.21+，`github.com/miekg/dns` v1.1.x；工作目录需先有 `go.mod` 声明 `module cskf-lab` 与 `require github.com/miekg/dns v1.1.x`，离线靶场使用本地模块缓存；产物不提交）
校验：`./DNS权威服务端编解码 --selftest`（只读核对四层配置合并、查询名文法、base32 TXT 分片、4/16 字节 IP 往返与 UDP 截断逻辑，不绑定端口、不发送网络包，退出 0 表示通过）

## 代码单元

源码按职责分为 16 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `DNS权威服务端编解码.go`。

### 1. 文件头、编译期默认宏与错误类型

本段给出 `DNS权威服务端编解码.go` 的依赖集合、编译期默认宏（以包级 `var` 声明，便于 `-ldflags -X` 覆盖）、协议上限常量与承载 D02 退出码/短码的 `cardError`。所有默认宏仅指向回环与保留测试域，运行期由四层合并结果覆盖。

```go
// DNS权威服务端编解码.go 第 1/16 段：文件头、编译期默认宏与错误类型
// DNS 权威服务端与 TXT/A 记录编解码 —— R-C2X-61 单文件源码（仅隔离靶场自建权威域）。
// 输入：命令行 > CSKF_* 环境变量 > JSON 配置 > 编译期默认宏；输出：UDP/TCP DNS 应答与 stderr JSON Lines。
// 依赖：Go 1.21+、github.com/miekg/dns v1.1.x；不递归转发、不执行命令、不写载荷文件。
package main

import (
	"bytes"          // JSON 词法扫描：按字节流逐 Token 校验重复键与尾随内容
	"encoding/base32" // RFC 4648 base32 无填充 TXT 编解码
	"encoding/json"  // JSON 配置解析与 JSON Lines 日志序列化
	"errors"         // errors.Is 判定端口/文件权限拒绝
	"fmt"            // --help 文本与使用说明输出
	"io"             // io.Writer（日志目标）与 io.EOF（JSON 结束判定）
	"net"            // IP 字面量校验、JoinHostPort 与 IPv4/IPv6 记录构造
	"os"             // 参数、环境变量、文件读取与标准错误输出
	"os/signal"      // 捕获 SIGINT/SIGTERM 以优雅关停双实例
	"strconv"        // seq 十进制解析、端口格式化与整数配置解析
	"strings"        // 域名归一化、查询名切分与字符集合法性校验
	"sync"           // 缓存与日志互斥
	"sync/atomic"    // 无锁计数器统计各 qtype、截断与 NXDOMAIN 次数
	"syscall"        // SIGTERM 信号常量
	"time"           // UTC 毫秒时间戳、缓存过期与启动等待超时
	"unicode/utf8"   // 配置文件 UTF-8 合法性校验

	"github.com/miekg/dns" // DNS 报文、RR 类型与 UDP/TCP 权威服务端
)

// 以下包级变量对应 D02 编译期默认宏，可用 -ldflags "-X main.defaultDomain=..." 覆盖；
// 仅含回环与保留测试域默认值，真实地址、凭据与域名不得编译进源码。
var (
	defaultDomain     = "lab.test"  // <DNS_DOMAIN>：隔离靶场保留测试域
	defaultListenHost = "127.0.0.1" // <DNS_BIND_IP>：仅回环监听
	defaultPort       = 53          // <PORT>：DNS 标准端口；非特权靶场改用 5353
	defaultDNSTTL     = 60          // <DNS_TTL>：固定低 TTL 秒数
	defaultMaxTxt     = 1024        // <MAX_TXT_BYTES>：单条 TXT 编码总长上限
	defaultMaxUDP     = 512         // <MAX_UDP_DNS>：UDP 无 EDNS0 应答基线
	defaultLogLevel   = "INFO"      // <LOG_LEVEL>：默认日志级别
)

// 协议与实现上限常量：255 来自 RFC 1035 单 character-string 限制，1 MiB 来自 D02 配置上限。
const (
	txtStringMax    = 255  // dns.TXT.Txt 单个字符串的最大字节数
	sessionHexLen   = 16   // <SESSION_ID>：16 位小写十六进制
	maxConfigBytes  = 1 << 20 // JSON 配置 ≤1 MiB
	maxPayloadBytes = 1 << 20 // --task-file / --upstream-file ≤1 MiB
	maxCacheEntries = 4096 // 重传缓存最大条数，防止无界增长
	maxLogMsgBytes  = 256  // D02：msg ≤256 字符
)

// cardError 把 D02 第 5.1 节退出码（0–4）与第 5.2 节短码一起带到 main 统一记日志。
type cardError struct {
	code   int    // 进程退出码：1 参数、2 网络、3 校验/帧、4 权限
	short  string // E_ARG / E_JSON / E_VERIFY / E_FRAME / E_NET / E_PERM / E_INTERNAL
	detail string // 单行简短原因，不写载荷、令牌或真实地址
}

// Error 实现 error 接口，供统一错误处理与 fatal 日志读取短码及原因。
func (e *cardError) Error() string { return e.short + ": " + e.detail }
```
条件：见卡头前提；`--selftest` 不触发监听，只使用本段的常量与默认值。
检测/噪声：无独立网络行为；包级默认值仅决定后续合并基线，不产生可观测事件。

### 2. 配置结构与命令行参数解析

本段定义 `Config` 结构与四层合并中的「编译期默认宏 → 命令行」两层。`cliSet` 记录被命令行显式设置的键，保证随后加载 JSON 与环境变量时不覆盖更高优先级取值；未知选项、缺值或整数语法错误退出 1（`E_ARG`）。

```go
// DNS权威服务端编解码.go 第 2/16 段：配置结构与命令行参数解析
// defaultConfig：返回编译期默认宏构成的初始配置；所有值只用于隔离靶场。
// 返回值：已填充默认域、监听 IP、端口、TTL、上限与日志级别的配置对象。
func defaultConfig() Config {
	// 默认值来自 build 期可覆盖的包级变量，不在源码中硬编码真实资产
	return Config{
		Domain:      defaultDomain,
		BindIP:      defaultListenHost,
		Port:        defaultPort,
		TTL:         uint32(defaultDNSTTL),
		MaxTxtBytes: defaultMaxTxt,
		MaxUDPDNS:   defaultMaxUDP,
		LogLevel:    defaultLogLevel,
		ConfigPath:  "./cskf.json",
		cliSet:      make(map[string]bool),
	}
}

// Config 保存四层合并后的最终值；cliSet 标记命令行显式键，用于保护高优先级取值。
type Config struct {
	Domain         string
	BindIP         string
	Port           int
	TTL            uint32
	MaxTxtBytes    int
	MaxUDPDNS      int
	LogLevel       string
	ConfigPath     string
	ConfigExplicit bool
	TaskFile       string
	UpstreamFile   string
	Selftest       bool
	Help           bool
	cliSet         map[string]bool
}

// parseArgs：逐项解析命令行选项并记录显式键；未知选项、缺值或整数语法错误退出 1（E_ARG）。
// 输入 args 不含程序名；输出直接写入 cfg；返回 *cardError 供 main 分类退出。
func parseArgs(args []string, cfg *Config) error {
	// 使用手工循环而非 flag 包，便于把「显式设置」精确记录到 cliSet
	for i := 0; i < len(args); i++ {
		// 无值布尔开关单独处理，避免误吞下一个参数
		switch args[i] {
		case "--selftest":
			cfg.Selftest = true
			continue
		case "--help", "-h":
			cfg.Help = true
			continue
		}
		// 其余选项必须是 "--key value" 成对出现
		if i+1 >= len(args) || !strings.HasPrefix(args[i], "--") {
			return &cardError{1, "E_ARG", "unknown option or missing value"}
		}
		key, val := args[i], args[i+1]
		i++ // 跳过已消费的值
		// 按选项名分派，并对数值参数做十进制语法检查
		switch key {
		case "--config":
			cfg.ConfigPath, cfg.ConfigExplicit, cfg.cliSet["config_path"] = val, true, true
		case "--dns-domain":
			cfg.Domain, cfg.cliSet["domain"] = val, true
		case "--dns-bind-ip":
			cfg.BindIP, cfg.cliSet["listen_host"] = val, true
		case "--dns-ttl":
			n, err := strconv.ParseUint(val, 10, 32)
			if err != nil {
				return &cardError{1, "E_ARG", "--dns-ttl must be a uint32"}
			}
			cfg.TTL, cfg.cliSet["dns_ttl"] = uint32(n), true
		case "--max-txt-bytes", "--max-udp-dns", "--dns-port":
			n, err := strconv.Atoi(val)
			if err != nil {
				return &cardError{1, "E_ARG", key + " must be an integer"}
			}
			// 三个整型选项共用解析，再按 key 写入对应字段
			switch key {
			case "--dns-port":
				cfg.Port, cfg.cliSet["port"] = n, true
			case "--max-txt-bytes":
				cfg.MaxTxtBytes, cfg.cliSet["max_txt_bytes"] = n, true
			default:
				cfg.MaxUDPDNS, cfg.cliSet["max_udp_dns"] = n, true
			}
		case "--log-level":
			cfg.LogLevel, cfg.cliSet["log_level"] = val, true
		case "--task-file":
			cfg.TaskFile, cfg.cliSet["task_file"] = val, true
		case "--upstream-file":
			cfg.UpstreamFile, cfg.cliSet["upstream_file"] = val, true
		default:
			// 未知参数直接拒绝，不 silently 忽略
			return &cardError{1, "E_ARG", "unknown option: " + key}
		}
	}
	return nil
}
```
条件：见卡头前提；命令行值优先于 JSON、环境变量与编译期默认宏；`--task-file` 与 `--upstream-file` 为本卡命令行专有选项。
检测/噪声：无独立行为，随主流程（`run` 配置合并）触发；解析失败只产生 `fatal` 日志。

### 3. 环境变量覆盖层

本段 `applyEnv` 按 D02 第 3.2 节用 `CSKF_*` 覆盖 JSON 与默认宏，但绝不覆盖 `cliSet` 中的命令行显式键；配置入口同样遵循 `--config > CSKF_CONFIG > ./cskf.json`。环境变量整型解析失败按 D02 记 `E_VERIFY`（退出 3），取值范围留待第 5 段 `validateConfig` 统一校验。

```go
// DNS权威服务端编解码.go 第 3/16 段：环境变量覆盖层
// applyEnv：按 D02 第 3.2 节用 CSKF_* 覆盖 JSON 与默认值，但绝不覆盖命令行显式键。
// 输入 cfg；环境变量类型不符返回 E_VERIFY（3），取值范围留待 validateConfig 检查。
func applyEnv(cfg *Config) error {
	// 配置入口优先级：--config > CSKF_CONFIG > ./cskf.json
	if v := os.Getenv("CSKF_CONFIG"); v != "" && !cfg.cliSet["config_path"] {
		cfg.ConfigPath, cfg.ConfigExplicit = v, true
	}
	// 字符串字段：非空环境变量覆盖低优先级取值
	for _, item := range []struct {
		key, env string
		dst      *string
	}{
		{"domain", "CSKF_DOMAIN", &cfg.Domain},
		{"listen_host", "CSKF_LISTEN_HOST", &cfg.BindIP},
		{"log_level", "CSKF_LOG_LEVEL", &cfg.LogLevel},
		{"task_file", "CSKF_TASK_FILE", &cfg.TaskFile},
		{"upstream_file", "CSKF_UPSTREAM_FILE", &cfg.UpstreamFile},
	} {
		if v := os.Getenv(item.env); v != "" && !cfg.cliSet[item.key] {
			*item.dst = v
		}
	}
	// 数值字段：环境变量须为十进制整数，解析失败按 E_VERIFY 退出 3
	for _, item := range []struct {
		key, env string
		dst      *int
	}{
		{"port", "CSKF_PORT", &cfg.Port},
		{"dns_ttl", "CSKF_DNS_TTL", nil},
		{"max_txt_bytes", "CSKF_MAX_TXT_BYTES", &cfg.MaxTxtBytes},
		{"max_udp_dns", "CSKF_MAX_UDP_DNS", &cfg.MaxUDPDNS},
	} {
		v := os.Getenv(item.env)
		if v == "" || cfg.cliSet[item.key] {
			continue
		}
		n, err := strconv.Atoi(v)
		if err != nil {
			return &cardError{3, "E_VERIFY", item.env + " is not a decimal integer"}
		}
		// TTL 是无符号 32 位字段，单独转换并写回
		if item.key == "dns_ttl" {
			if n < 0 || n > 0xffffffff {
				return &cardError{3, "E_VERIFY", "CSKF_DNS_TTL out of uint32 range"}
			}
			cfg.TTL = uint32(n)
		} else {
			*item.dst = n
		}
	}
	return nil
}
```
条件：见卡头前提；命令行值优先于 `CSKF_*`，环境变量优先于 JSON；`--task-file` 与 `--upstream-file` 的环境变量为本卡扩展项，同类命名规则。
检测/噪声：无独立行为，随主流程（`run` 配置合并）触发；解析失败只产生 `fatal` 日志。

### 4. 严格 JSON 对象解析

本段实现 `loadJSONObject`：显式指定的配置文件必须存在，默认路径不存在则跳过文件层；读文件后先校验大小、UTF-8 与 BOM，再用 `json.Decoder.Token()` 逐 Token 扫描，检出重复键、顶层非对象与尾随内容，避免 Go 标准 `json.Unmarshal` 默认容忍重复键的差异。

```go
// DNS权威服务端编解码.go 第 4/16 段：严格 JSON 对象解析
// loadJSONObject：读取并严格校验 JSON 配置文件，返回顶层字段的原始值映射。
// 输入 path 与 explicit（是否显式指定）；文件不存在时仅默认路径允许跳过（返回 nil, nil）。
// 失败分支：权限拒绝 E_PERM(4)，显式路径缺失 E_ARG(1)，语法/编码/重复键等 E_JSON(3)。
func loadJSONObject(path string, explicit bool) (map[string]json.RawMessage, error) {
	// 读取配置字节；显式路径不可读按 E_ARG，权限拒绝按 E_PERM
	data, err := os.ReadFile(path)
	if err != nil {
		if os.IsPermission(err) || errors.Is(err, syscall.EACCES) {
			return nil, &cardError{4, "E_PERM", "config file read denied"}
		}
		if !explicit && os.IsNotExist(err) {
			return nil, nil // 默认路径缺失：跳过文件层，继续合并环境/宏
		}
		return nil, &cardError{1, "E_ARG", "config file unavailable"}
	}
	// D02 上限与编码检查：UTF-8 无 BOM、≤1 MiB
	if len(data) > maxConfigBytes {
		return nil, &cardError{3, "E_JSON", "config exceeds 1 MiB"}
	}
	if !utf8.Valid(data) || bytes.HasPrefix(data, []byte{0xef, 0xbb, 0xbf}) {
		return nil, &cardError{3, "E_JSON", "config must be valid UTF-8 without BOM"}
	}
	// Token 级扫描：用容器栈区分顶层键/值与嵌套结构，检测重复键及尾随内容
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
				// 顶层键的值若是容器，消费完该容器后重新等待下一个键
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
		// 标量 Token：在顶层对象内严格区分「键」与「值」两种位置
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
	// 栈必须恰好回到空且无尾随 Token（dec.More 为 false 由 EOF 与语法解析保证）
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
条件：见卡头前提；默认 `./cskf.json` 不存在不报错，显式 `--config` 或 `CSKF_CONFIG` 指定但不存在退出 1。
检测/噪声：无独立行为，随主流程（`run` 配置合并）触发；只记录错误短码，不打印配置内容。

### 5. JSON 字段应用与最终配置校验

本段把 JSON 顶层字段按 `cliSet` 保护规则合并进 `Config`，未知字段计数并忽略（按 D02 第 3.1 节在 `WARN` 记一次且不打印字段值），随后集中校验域名、IP、端口、TTL、上限与日志级别。字段类型不符归 `E_VERIFY`（3），取值越界归 `E_ARG`（1）。

```go
// DNS权威服务端编解码.go 第 5/16 段：JSON 字段应用与最终配置校验
// applyJSON：仅把未被命令行显式设置的已知字段写入 cfg；返回未知字段数量供调用方记 WARN。
// 输入 raw 为顶层字段映射；JSON 字段类型不符返回 E_VERIFY(3)。
func applyJSON(cfg *Config, raw map[string]json.RawMessage) (int, error) {
	unknown := 0
	// 字符串字段：反序列化失败即类型不符（如给出数字而非字符串）
	for _, item := range []struct {
		key string
		dst *string
	}{
		{"domain", &cfg.Domain},
		{"listen_host", &cfg.BindIP},
		{"log_level", &cfg.LogLevel},
		{"task_file", &cfg.TaskFile},
		{"upstream_file", &cfg.UpstreamFile},
	} {
		v, ok := raw[item.key]
		if !ok || cfg.cliSet[item.key] {
			continue
		}
		if err := json.Unmarshal(v, item.dst); err != nil {
			return unknown, &cardError{3, "E_VERIFY", "JSON field " + item.key + " must be a string"}
		}
	}
	// 整型字段：端口、TTL 与各上限共用解析，拒绝字符串或浮点写法
	for _, item := range []struct {
		key string
		dst *int
	}{
		{"port", &cfg.Port},
		{"dns_ttl", nil},
		{"max_txt_bytes", &cfg.MaxTxtBytes},
		{"max_udp_dns", &cfg.MaxUDPDNS},
	} {
		v, ok := raw[item.key]
		if !ok || cfg.cliSet[item.key] {
			continue
		}
		var n int
		if err := json.Unmarshal(v, &n); err != nil {
			return unknown, &cardError{3, "E_VERIFY", "JSON field " + item.key + " must be an integer"}
		}
		// TTL 为 uint32，先判非负与上限再写回
		if item.key == "dns_ttl" {
			if n < 0 || n > 0xffffffff {
				return unknown, &cardError{1, "E_ARG", "dns_ttl out of range"}
			}
			cfg.TTL = uint32(n)
		} else {
			*item.dst = n
		}
	}
	// 未知字段只计数，不回显值，由调用方在 WARN 级别记一条
	for k := range raw {
		if !cfg.cliSet[k] && !knownJSONKey(k) {
			unknown++
		}
	}
	return unknown, nil
}

// knownJSONKey：枚举本卡读取的 JSON 字段名，用于统计未知字段。
func knownJSONKey(k string) bool {
	// 本卡不读 c2_host、auth_token 等与 DNS 权威无关的 D02 字段
	switch k {
	case "domain", "listen_host", "port", "dns_ttl", "max_txt_bytes",
		"max_udp_dns", "log_level", "task_file", "upstream_file":
		return true
	}
	return false
}

// validateConfig：集中校验四层合并后的最终配置，越界或格式非法统一按 E_ARG(1) 退出。
func validateConfig(cfg *Config) error {
	// 域名：小写 FQDN、逐段检查字符集与首尾连字符，且不能是 IP 字面量
	if !validDomain(cfg.Domain) {
		return &cardError{1, "E_ARG", "invalid <DNS_DOMAIN>"}
	}
	// 监听地址：要求 IPv4/IPv6 字面量，不接受域名或带端口写法
	if net.ParseIP(cfg.BindIP) == nil {
		return &cardError{1, "E_ARG", "invalid <DNS_BIND_IP>"}
	}
	// 端口、TTL、TXT 上限与 UDP 上限分别按协议与 D02 约束校验
	if cfg.Port < 1 || cfg.Port > 65535 {
		return &cardError{1, "E_ARG", "<PORT> out of 1..65535"}
	}
	if cfg.TTL < 1 || cfg.TTL > 3600 {
		return &cardError{1, "E_ARG", "<DNS_TTL> out of 1..3600"}
	}
	if cfg.MaxTxtBytes < 64 || cfg.MaxTxtBytes > 4096 {
		return &cardError{1, "E_ARG", "<MAX_TXT_BYTES> out of 64..4096"}
	}
	if cfg.MaxUDPDNS < 512 || cfg.MaxUDPDNS > 4096 {
		return &cardError{1, "E_ARG", "<MAX_UDP_DNS> out of 512..4096"}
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
条件：见卡头前提；JSON 值为 `null` 时 `json.Unmarshal` 到 string/int 不改变原值（保留低优先级层取值），属于可接受行为。
检测/噪声：无独立行为，随主流程（配置合并）触发；未知字段仅记数量，不打印字段名或值。

### 6. JSON Lines 日志与错误输出

本段实现 D02 第 4 节的日志器：固定字段每行必出、可选字段为指针以避免 `null` 占位，按 `<LOG_LEVEL>` 过滤，`msg` 截断至 256 字符以内，单行写 `stderr` 并加 `\n`。`fatalErr` 把 `cardError` 的退出码与短码统一落到 `fatal` 事件。

```go
// DNS权威服务端编解码.go 第 6/16 段：JSON Lines 日志与错误输出
// logFields 汇总一条日志的可选与必填字段；bytes/duration 用指针以区分「未填」与「值为 0」。
type logFields struct {
	level, event, session, msg, errStr, remote string
	rc                                        int
	bytes, duration                           *int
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
	// 数值越大越严重，低于阈值的事件直接丢弃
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
	// 换行与回车会破坏 JSON Lines 的单行约定
	s = strings.NewReplacer("\r", " ", "\n", " ").Replace(s)
	r := []rune(s)
	// 超出 256 字符时保留前缀，不写载荷内容
	if len(r) > maxLogMsgBytes {
		r = r[:maxLogMsgBytes]
	}
	return string(r)
}

// emit：按级别过滤后序列化一条 JSON Lines 记录；序列化失败静默跳过，不影响 DNS 服务。
// 输入 f 含事件名、rc（0–4）、会话 ID 与可选数值字段；不打印任务字节或上行分片。
func (l *Logger) emit(f logFields) {
	// 低于配置级别的消息直接返回，不做格式化
	if logLevelNum(f.level) < l.levelNum {
		return
	}
	// 时间戳固定 RFC 3339 UTC 毫秒带 Z
	rec := logRecord{
		TS:         time.Now().UTC().Format("2006-01-02T15:04:05.000Z"),
		Level:      f.level,
		Component:  "dns-authoritative",
		Event:      f.event,
		SessionID:  f.session,
		TaskID:     "", // 本卡无任务 ID 上下文
		RC:         f.rc,
		Msg:        clampMsg(f.msg),
		Err:        f.errStr,
		RemoteAddr: f.remote,
		Bytes:      f.bytes,
		DurationMS: f.duration,
	}
	// 单条日志 ≤4 KiB；msg 已截断，其余字段均为短字符串或整数
	line, err := json.Marshal(rec)
	if err != nil {
		return
	}
	// 持锁写整行，避免并发 handler 交叉写出半行
	l.mu.Lock()
	defer l.mu.Unlock()
	_, _ = l.w.Write(append(line, '\n'))
}

// fatalErr：把 *cardError 的退出码与「短码: 原因」写成 ERROR 级 fatal 事件。
func (l *Logger) fatalErr(e *cardError) {
	// 非 cardError 分支由调用方包装为 E_INTERNAL，保证 e 非空
	l.emit(logFields{level: "ERROR", event: "fatal", rc: e.code, msg: "aborted", errStr: e.Error()})
}
```
条件：见卡头前提；`stderr` 归调用方重定向并限制为仅当前用户可读写。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、长度与短码，不含任务与上行分片原文。

### 7. 服务端内存状态、缓存与演示载荷

本段定义 `State`：持有合并后的配置、日志器、重传缓存、本地注入的任务/上行演示字节与一组原子计数器。`demoTaskPayload` 生成约 468 字节确定性 ASCII 文本（base32 编码约 749 字节，默认 `<MAX_TXT_BYTES>=1024` 下切成 3 个 ≤255 字节 TXT 串），`demoUpstreamPayload` 生成 64 字节确定性上行演示字节；用户也可用本地只读文件替换两者。

```go
// DNS权威服务端编解码.go 第 7/16 段：服务端内存状态、缓存与演示载荷
// cacheEntry 保存一条可重传的成功应答与其过期时间；TTL 与 <DNS_TTL> 绑定。
type cacheEntry struct {
	msg     *dns.Msg
	expires time.Time
}

// State 是 UDP/TCP 两个 dns.Server 共享的内存状态；计数器用 atomic.Uint64 无锁更新。
type State struct {
	cfg             Config
	log             *Logger
	mu              sync.Mutex
	cache           map[string]cacheEntry
	taskPayload     []byte // 下行任务原始字节（TXT 编码输入）
	upstreamPayload []byte // 上行分片原始字节（A/AAAA 编码输入）
	qTotal          atomic.Uint64
	qTXT            atomic.Uint64
	qA              atomic.Uint64
	qAAAA           atomic.Uint64
	qOther          atomic.Uint64
	cacheHit        atomic.Uint64
	truncated       atomic.Uint64
	nxdomain        atomic.Uint64
	frameErr        atomic.Uint64
	queryErr        atomic.Uint64
}

// demoTaskPayload：生成确定性演示任务字节（非真实载荷、无命令内容），便于复现多串 TXT 分片。
func demoTaskPayload() []byte {
	// 固定 12 段编号文本，总长 < 640 字节，保证默认 1024 字节 base32 上限内可完整编码
	const unit = "cskf-lab-demo-task: TXT/A codec #00\n"
	var b strings.Builder
	// 每段加两位序号，使不同字节位置可核对分片拼接顺序
	for i := 0; i < 12; i++ {
		b.WriteString(fmt.Sprintf("[%02d] %s", i, unit))
	}
	return []byte(b.String())
}

// demoUpstreamPayload：生成 64 字节确定性上行演示字节，供 A/AAAA 分片索引取用。
func demoUpstreamPayload() []byte {
	// 仅作 4/16 字节 IPv4/IPv6 编解码往返演示，不含真实网络地址或凭据
	const seed = "cskf-lab-upstream-4B-16B-fragment-demo-payload-0123456789ABCDEF"
	b := []byte(seed)
	// 截断或补 deterministic 字节到 64 字节，保证 4 与 16 均能整除
	if len(b) > 64 {
		return b[:64]
	}
	for len(b) < 64 {
		b = append(b, byte('a'+len(b)%26))
	}
	return b
}

// loadPayload：从本地只读文件读取演示字节；路径为空时返回内置确定性字节。
// 文件大小上限 1 MiB；权限拒绝 E_PERM(4)，空文件或读取失败 E_ARG(1)。
func loadPayload(path string, fallback []byte) ([]byte, error) {
	// 未指定路径时直接使用内置演示字节，不触碰磁盘
	if path == "" {
		return fallback, nil
	}
	// 只读打开，不创建、不修改、不写出任何载荷文件
	data, err := os.ReadFile(path)
	if err != nil {
		if os.IsPermission(err) || errors.Is(err, syscall.EACCES) {
			return nil, &cardError{4, "E_PERM", "payload file read denied"}
		}
		return nil, &cardError{1, "E_ARG", "payload file unavailable"}
	}
	// 空文件无法编码出有意义的分片；超 1 MiB 拒绝以免消耗内存
	if len(data) == 0 || len(data) > maxPayloadBytes {
		return nil, &cardError{1, "E_ARG", "payload file size out of 1..1048576"}
	}
	return data, nil
}

// newState：合并配置、日志与演示载荷，初始化空缓存，构造共享状态对象。
func newState(cfg Config, log *Logger) (*State, error) {
	// 任务与上行载荷分别可独立替换，便于单独核对 TXT 与 A/AAAA 分支
	task, err := loadPayload(cfg.TaskFile, demoTaskPayload())
	if err != nil {
		return nil, err
	}
	up, err := loadPayload(cfg.UpstreamFile, demoUpstreamPayload())
	if err != nil {
		return nil, err
	}
	return &State{
		cfg:             cfg,
		log:             log,
		cache:           make(map[string]cacheEntry),
		taskPayload:     task,
		upstreamPayload: up,
	}, nil
}

// cacheKey：把会话、十进制 seq 与 qtype 组合为缓存键，避免不同查询类型共享同一分片。
func cacheKey(session string, seq uint32, qtype uint16) string {
	// 使用分隔符拼接，session 固定 16 位十六进制，不存在歧义碰撞
	return fmt.Sprintf("%s|%d|%d", session, seq, qtype)
}
```
条件：见卡头前提；`--task-file`/`--upstream-file` 仅读本地自备测试文件，不写文件、不执行内容。
检测/噪声：无独立网络行为；加载结果由 `config.loaded` 与后续 `dns.txt`/`dns.a`/`dns.aaaa` 间接反映，不记录载荷字节。

### 8. 查询名文法与域名合法性校验

本段实现 `parseQueryName` 与 `validDomain`。查询名只允许 `<seq>.<session>.<DNS_DOMAIN>`：先归一化大小写与尾点，再剥离权威域后缀并把剩余标签拆成恰好两段；`<seq>` 为十进制 `uint32`，`<session>` 为 16 位小写十六进制。任一不符返回错误，由 handler 统一回 NXDOMAIN 并计数。

```go
// DNS权威服务端编解码.go 第 8/16 段：查询名文法与域名合法性校验
// validDomain：校验 D02 <DNS_DOMAIN> 为小写 FQDN、各段仅 [a-z0-9-] 且不以 '-' 开头/结尾。
func validDomain(s string) bool {
	// 总体长度 ≤253，且不能是 IP 字面量（权威域应是域名）
	if len(s) < 3 || len(s) > 253 || net.ParseIP(s) != nil {
		return false
	}
	// 允许输入不带尾点，但拒绝空段或以 '.' 开头
	trimmed := strings.TrimSuffix(s, ".")
	if trimmed == "" || strings.HasPrefix(trimmed, ".") {
		return false
	}
	// 逐段检查字符集与首尾连字符，单段长度按 DNS 上限 63
	for _, label := range strings.Split(trimmed, ".") {
		if len(label) == 0 || len(label) > 63 || label[0] == '-' || label[len(label)-1] == '-' {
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

// isHex16：判断会话标签是否为 16 位小写十六进制（D02 <SESSION_ID> 格式）。
func isHex16(s string) bool {
	// 长度必须恰好 16，且每个字符落在 0-9 或 a-f
	if len(s) != sessionHexLen {
		return false
	}
	for i := 0; i < len(s); i++ {
		c := s[i]
		if !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')) {
			return false
		}
	}
	return true
}

// parseQueryName：把 q.Name 解析为十进制 seq 与 session；非法子域返回 error 由 handler 回 NXDOMAIN。
// 输入 qname 为 DNS 查询名（可带尾点），domain 为已校验的权威域；输出 seq 与会话字符串。
func parseQueryName(qname, domain string) (uint32, string, error) {
	// DNS 名不区分大小写，统一转小写并补尾点后再做后缀比较
	full := strings.ToLower(dns.Fqdn(qname))
	base := strings.ToLower(dns.Fqdn(domain))
	// 必须属于本权威域，且在其左侧有子域标签
	if !strings.HasSuffix(full, "."+base) {
		return 0, "", errors.New("out of bailiwick")
	}
	// 剥掉 ".base" 后剩余 "<seq>.<session>"
	rest := strings.TrimSuffix(full, "."+base)
	parts := strings.Split(rest, ".")
	if len(parts) != 2 {
		return 0, "", errors.New("expected <seq>.<session>")
	}
	// seq 为十进制 uint32（1–10 位），拒绝带符号或额外字符
	seq, err := strconv.ParseUint(parts[0], 10, 32)
	if err != nil || len(parts[0]) > 10 {
		return 0, "", errors.New("invalid seq label")
	}
	// session 必须匹配 16 位小写十六进制
	if !isHex16(parts[1]) {
		return 0, "", errors.New("invalid session label")
	}
	return uint32(seq), parts[1], nil
}
```
条件：见卡头前提；只接受本权威域后缀，任何越权域名在 handler 内按未知子域处理。
检测/噪声：无独立网络行为；解析失败触发 `dns.nxdomain` 并计入 `nxdomain_total`，对应查询名长度/熵与 NXDOMAIN 比例观测。

### 9. TXT 下行编解码（base32 无填充与 255 字节分片）

本段实现 TXT 分支的编解码：`encodeTXTChunks` 用 RFC 4648 无填充 base32 编码任务字节，按 255 字节切成多个 character-string，超出 `<MAX_TXT_BYTES>` 即返回 `E_FRAME`；`decodeTXTChunks` 提供按序拼接与反解码，供 `--selftest` 做往返断言；`buildTXTAnswer` 组装 `dns.TXT` 并写入固定 TTL。

```go
// DNS权威服务端编解码.go 第 9/16 段：TXT 下行编解码（base32 无填充与 255 字节分片）
// b32NoPad：RFC 4648 base32 字母表 A-Z2-7，禁用 '=' 填充以缩短编码后长度。
var b32NoPad = base32.StdEncoding.WithPadding(base32.NoPadding)

// encodeTXTChunks：把任务字节编码为不超过 maxTotal 的 255 字节 TXT 字符串切片。
// 输入 payload 与 maxTotal（<MAX_TXT_BYTES>）；超限返回 E_FRAME(3)，不截断载荷。
func encodeTXTChunks(payload []byte, maxTotal int) ([]string, error) {
	// base32 无填充编码，输出仅含 A-Z2-7，适合 DNS 文本记录
	encoded := b32NoPad.EncodeToString(payload)
	// 总长上限按编码后字节数计，超限直接拒绝以免客户端重组出残缺任务
	if len(encoded) > maxTotal {
		return nil, &cardError{3, "E_FRAME", "base32 TXT exceeds <MAX_TXT_BYTES>"}
	}
	// RFC 1035：每个 character-string 最多 255 字节，按序放入 Txt 数组
	var chunks []string
	// 末段不足 255 字节时直接取剩余部分
	for len(encoded) > txtStringMax {
		chunks = append(chunks, encoded[:txtStringMax])
		encoded = encoded[txtStringMax:]
	}
	if len(encoded) > 0 {
		chunks = append(chunks, encoded)
	}
	return chunks, nil
}

// decodeTXTChunks：按序拼接多个 TXT 字符串并做 base32 无填充解码，供离线自检往返核对。
// 输入客户端视角收到的字符串数组；非法字符或超长串返回 E_VERIFY(3)。
func decodeTXTChunks(chunks []string) ([]byte, error) {
	// 逐串校验 255 字节上限并按数组顺序拼接，顺序错乱即还原失败
	var joined strings.Builder
	for _, s := range chunks {
		if len(s) > txtStringMax {
			return nil, &cardError{3, "E_VERIFY", "TXT character-string exceeds 255 bytes"}
		}
		joined.WriteString(s)
	}
	// base32 无填充解码失败说明串被截断或混入非法字符
	data, err := b32NoPad.DecodeString(joined.String())
	if err != nil {
		return nil, &cardError{3, "E_VERIFY", "invalid base32 TXT payload"}
	}
	return data, nil
}

// buildTXTAnswer：构造带固定 TTL 的 dns.TXT 记录，并返回编码后字节数供日志统计。
// 输入查询名、TTL、TXT 上限与原始任务字节；超限返回 E_FRAME(3)。
func buildTXTAnswer(name string, ttl uint32, maxTotal int, payload []byte) (*dns.TXT, int, error) {
	// 先编码并切分，任何超长都在构造 RR 之前拦下
	chunks, err := encodeTXTChunks(payload, maxTotal)
	if err != nil {
		return nil, 0, err
	}
	// 累计编码字节数，作为日志 bytes 字段（不含 DNS 头部开销）
	encodedBytes := 0
	for _, s := range chunks {
		encodedBytes += len(s)
	}
	// RR 头写入固定 TTL，防止解析器把任务分片缓存过久
	rr := &dns.TXT{
		Hdr: dns.RR_Header{Name: name, Rrtype: dns.TypeTXT, Class: dns.ClassINET, Ttl: ttl},
		Txt: chunks,
	}
	return rr, encodedBytes, nil
}
```
条件：见卡头前提；`<MAX_TXT_BYTES>` 须 ≥64 且 ≤4096，单 character-string 上限固定 255 字节。
检测/噪声：TXT 长度分布集中在多个 255 字节串与一个余数串的组合；对应 `dns.txt` 与 `dns.frame`/`dns.truncated` 事件及 TXT 应答长度观测。

### 10. A/AAAA 上行分片编解码（4/16 字节 IPv4/IPv6）

本段把 4 字节与 16 字节上行分片分别编码为 `dns.A` 与 `dns.AAAA` 记录：`fragmentAt` 按 `seq` 与分片宽度从演示上行字节中确定性取片并补位，`bytesToIPv4`/`ipv4ToBytes` 与 `bytesToIPv6`/`ipv6ToBytes` 提供双向转换供 `--selftest` 断言。合成地址只在靶场报文中出现，不发起连接。

```go
// DNS权威服务端编解码.go 第 10/16 段：A/AAAA 上行分片编解码（4/16 字节 IPv4/IPv6）
// fragmentAt：按 seq 与宽度 size 从上行演示字节中确定性切出一片，尾部补位保证恰好 size 字节。
func fragmentAt(payload []byte, seq uint32, size int) []byte {
	// payload 非空由 newState 保证；起始偏移按分片序号循环推进
	start := int(uint64(seq)*uint64(size)) % len(payload)
	out := make([]byte, size)
	// 环形拷贝：跨末尾时回绕读取，保证任何 seq 都有确定输出
	for i := 0; i < size; i++ {
		b := payload[(start+i)%len(payload)]
		// 补位阶段混入 seq 低字节，避免分片出现全零地址
		if start+i >= len(payload) {
			b ^= byte(seq)
		}
		out[i] = b
	}
	return out
}

// bytesToIPv4：把恰好 4 字节的上行分片包装为 net.IPv4；长度不符返回 E_VERIFY(3)。
func bytesToIPv4(b []byte) (net.IP, error) {
	// A 记录固定 4 字节；net.IPv4 返回 16 字节表示但内容为 IPv4-mapped 形式
	if len(b) != 4 {
		return nil, &cardError{3, "E_VERIFY", "A fragment must be 4 bytes"}
	}
	return net.IPv4(b[0], b[1], b[2], b[3]).To4(), nil
}

// ipv4ToBytes：从 A 记录的 net.IP 取回 4 字节原始分片，供自检往返比较。
func ipv4ToBytes(ip net.IP) ([]byte, error) {
	// To4 同时接受 4 字节与 IPv4-mapped 16 字节形式
	v4 := ip.To4()
	if v4 == nil || len(v4) != 4 {
		return nil, &cardError{3, "E_VERIFY", "not an IPv4 address"}
	}
	return append([]byte(nil), v4...), nil
}

// bytesToIPv6：把恰好 16 字节的上行分片包装为 net.IP；长度不符返回 E_VERIFY(3)。
func bytesToIPv6(b []byte) (net.IP, error) {
	// AAAA 记录固定 16 字节；复制入参避免共享底层数组被后续改写
	if len(b) != 16 {
		return nil, &cardError{3, "E_VERIFY", "AAAA fragment must be 16 bytes"}
	}
	return net.IP(append([]byte(nil), b...)), nil
}

// ipv6ToBytes：从 AAAA 记录的 net.IP 取回 16 字节原始分片，供自检往返比较。
func ipv6ToBytes(ip net.IP) ([]byte, error) {
	// To16 会把 IPv4 扩展为 IPv4-mapped，因此先排除 4 字节输入
	v6 := ip.To16()
	if v6 == nil || len(v6) != 16 || ip.To4() != nil {
		return nil, &cardError{3, "E_VERIFY", "not an IPv6 address"}
	}
	return append([]byte(nil), v6...), nil
}

// buildAAnswer：构造携带 4 字节上行分片的 dns.A 记录与固定 TTL。
func buildAAnswer(name string, ttl uint32, payload []byte, seq uint32) (*dns.A, int, error) {
	// 按 seq 取 4 字节并包装为 IPv4 字面量
	ip, err := bytesToIPv4(fragmentAt(payload, seq, 4))
	if err != nil {
		return nil, 0, err
	}
	// TTL 与 TXT 分支一致，均为 <DNS_TTL>
	return &dns.A{Hdr: dns.RR_Header{Name: name, Rrtype: dns.TypeA, Class: dns.ClassINET, Ttl: ttl}, A: ip}, 4, nil
}

// buildAAAAAnswer：构造携带 16 字节上行分片的 dns.AAAA 记录与固定 TTL。
func buildAAAAAnswer(name string, ttl uint32, payload []byte, seq uint32) (*dns.AAAA, int, error) {
	// 按 seq 取 16 字节并包装为 IPv6 字面量
	ip, err := bytesToIPv6(fragmentAt(payload, seq, 16))
	if err != nil {
		return nil, 0, err
	}
	// AAAA 扩到 16 字节，单次可承载 4 倍于 A 的上行数据
	return &dns.AAAA{Hdr: dns.RR_Header{Name: name, Rrtype: dns.TypeAAAA, Class: dns.ClassINET, Ttl: ttl}, AAAA: ip}, 16, nil
}
```
条件：见卡头前提；A/AAAA 的 4/16 字节是原始分片，不可当作真实可达 IP 使用。
检测/噪声：A/AAAA 应答 IP 呈高随机性与序号相关模式；对应 `dns.a`/`dns.aaaa` 事件与「A 记录应答序号+长度模式」观测。

### 11. 应答构造与 qtype 分支

本段 `buildResponse` 按 `q.Qtype` 分派到 TXT 下行、A/AAAA 上行三组编解码，统一在 RR 头写入 `<DNS_TTL>` 并关闭递归可用位；不支持的 qtype 回 `NOTIMP` 并计入 `qOther`。返回的 `payloadBytes` 是载荷字节数（不含 DNS 头部），供日志与截断判断使用。

```go
// DNS权威服务端编解码.go 第 11/16 段：应答构造与 qtype 分支
// buildResponse：按 qtype 构造 TXT/A/AAAA 权威应答，返回应答报文与载荷字节数。
// 输入 req、共享状态 st 及已校验的 seq/session；失败（TXT 超 <MAX_TXT_BYTES>）返回 E_FRAME(3)。
func buildResponse(req *dns.Msg, st *State, seq uint32, session string) (*dns.Msg, int, error) {
	// SetReply 会复制请求 ID、Question 与 RD 标志，保证解析器能匹配事务
	m := new(dns.Msg)
	m.SetReply(req)
	// 本服务只回答自建权威域，绝不代查外部递归
	m.Authoritative = true
	m.RecursionAvailable = false
	q := req.Question[0]
	var (
		rr    dns.RR
		nbyte int
		err   error
	)
	// 按 qtype 分派：TXT 下行任务，A/AAAA 上行分片
	switch q.Qtype {
	case dns.TypeTXT:
		// TXT 分支：base32 无填充并按 255 字节切串，总长受 <MAX_TXT_BYTES> 约束
		st.qTXT.Add(1)
		rr, nbyte, err = buildTXTAnswer(q.Name, st.cfg.TTL, st.cfg.MaxTxtBytes, st.taskPayload)
	case dns.TypeA:
		// A 分支：4 字节 IPv4 承载一个上行分片
		st.qA.Add(1)
		rr, nbyte, err = buildAAnswer(q.Name, st.cfg.TTL, st.upstreamPayload, seq)
	case dns.TypeAAAA:
		// AAAA 分支：16 字节 IPv6 承载扩位后的上行分片
		st.qAAAA.Add(1)
		rr, nbyte, err = buildAAAAAnswer(q.Name, st.cfg.TTL, st.upstreamPayload, seq)
	default:
		// 其他 qtype 不编造记录，回 NOTIMP 并计数
		st.qOther.Add(1)
		m.Rcode = dns.RcodeNotImplemented
		return m, 0, nil
	}
	// 编解码失败通常意味着 TXT 超过上限，交给 handler 转 SERVFAIL 并记 E_FRAME
	if err != nil {
		return nil, 0, err
	}
	// 固定 TTL 已写入 RR_Header；此处统一挂载答案
	m.Answer = []dns.RR{rr}
	return m, nbyte, nil
}
```
条件：见卡头前提；`session` 已通过 16 位十六进制校验，本段仅用于缓存键与日志上下文。
检测/噪声：`qtype` 分布（TXT 偏下行、A/AAAA 偏上行）与固定 TTL 是可观测组合；对应 `dns.txt`/`dns.a`/`dns.aaaa` 事件。

### 12. UDP 截断、Pack 与重复 seq 重传缓存

本段先按 RFC 1035 与 EDNS0 计算 UDP 应答上限，用 `m.Pack()` 的实际字节数判定是否置 `TC=1` 并清空 `Answer`；再实现带 TTL 过期与容量上限的 `(session, seq, qtype)` 缓存，保证重复 seq 返回一致分片，命中时由 handler 改写 `Id`。

```go
// DNS权威服务端编解码.go 第 12/16 段：UDP 截断、Pack 与重复 seq 重传缓存
// udpLimitFor：无 EDNS0 时基线 512 字节，有 EDNS0 时取 min(通告 UDP 尺寸, <MAX_UDP_DNS>)。
func udpLimitFor(req *dns.Msg, maxUDP int) int {
	// 无 EDNS0 的传统 UDP DNS 上限是 512 字节，同时受 <MAX_UDP_DNS> 约束
	limit := 512
	if maxUDP < limit {
		limit = maxUDP
	}
	// 带 EDNS0 OPT 时允许更大报文，但仍不超过服务端上限
	if opt := req.IsEdns0(); opt != nil {
		if adv := int(opt.UDPSize()); adv > 0 && adv < limit {
			limit = adv
		}
	}
	return limit
}

// packAnswer：按传输协议打包应答；UDP 超限时置 TC=1 且清空 Answer，返回 (字节, 是否截断, 错误)。
func packAnswer(m *dns.Msg, netName string, maxUDP int, req *dns.Msg) ([]byte, bool, error) {
	// 先按未截断形态打包，获得包含名称压缩的真实报文长度
	buf, err := m.Pack()
	if err != nil {
		return nil, false, err
	}
	// TCP 不受 512 字节限制，直接返回完整应答
	if netName != "udp" {
		return buf, false, nil
	}
	// 与 UDP 上限比较；m.Len() 可能因压缩估计偏差，必须用 Pack 实际长度
	if len(buf) <= udpLimitFor(req, maxUDP) {
		return buf, false, nil
	}
	// 超限时构造截断应答：保留头部与 Question，置 TC=1 并清空 Answer
	trunc := new(dns.Msg)
	trunc.SetReply(req)
	trunc.Authoritative = true
	trunc.RecursionAvailable = false
	trunc.Truncated = true
	// 重新打包，客户端据此改走 TCP 重试
	buf, err = trunc.Pack()
	return buf, true, err
}

// cacheGet：查 (session, seq, qtype) 重传缓存；命中且未过期返回应答副本。
func (st *State) cacheGet(session string, seq uint32, qtype uint16) (*dns.Msg, bool) {
	// 缓存只在进程内共享，持锁读取避免与淘汰并发
	st.mu.Lock()
	defer st.mu.Unlock()
	// 过期项视为未命中，由调用方重新构造应答
	e, ok := st.cache[cacheKey(session, seq, qtype)]
	if !ok || time.Now().After(e.expires) {
		return nil, false
	}
	return e.msg.Copy(), true
}

// cachePut：缓存非截断成功应答；先清过期项，超容量再淘汰任意一项保持有界。
func (st *State) cachePut(session string, seq uint32, qtype uint16, m *dns.Msg) {
	// 持锁维护缓存与过期时间
	st.mu.Lock()
	defer st.mu.Unlock()
	now := time.Now()
	// 顺带清理过期项，避免反复淘汰仍有效的条目
	for k, e := range st.cache {
		if now.After(e.expires) {
			delete(st.cache, k)
		}
	}
	// 容量满时删除一个已有条目，保证缓存内存上限可控
	for len(st.cache) >= maxCacheEntries {
		for k := range st.cache {
			delete(st.cache, k)
			break
		}
	}
	// TTL 与 <DNS_TTL> 一致，到期后不再复用缓存应答
	st.cache[cacheKey(session, seq, qtype)] = cacheEntry{
		msg:     m.Copy(),
		expires: now.Add(time.Duration(st.cfg.TTL) * time.Second),
	}
}
```
条件：见卡头前提；截断应答与 NXDOMAIN 不入缓存，缓存只在进程存活期内有效。
检测/噪声：重复 seq 的应答字节完全一致（仅 DNS 事务 ID 不同），对应 `dns.cache.hit` 事件与解析器重传/低 TTL 观测。

### 13. DNS handler 主流程与 NXDOMAIN 计数

本段 `handle` 是 UDP/TCP 两个 `dns.Server` 共用的 `dns.HandlerFunc`：依次完成报文校验、`<seq>.<session>.<DNS_DOMAIN>` 解析、重复 seq 缓存命中、qtype 编解码、UDP 截断与写回，并对未知子域回 NXDOMAIN、对帧超限回 SERVFAIL，全程记录原子计数与 JSON Lines 日志。

```go
// DNS权威服务端编解码.go 第 13/16 段：DNS handler 主流程与 NXDOMAIN 计数
// g_state 由 run 初始化后被两个 dns.Server 的 handler 只读共享；handle 符合 dns.HandlerFunc 签名。
var g_state *State

// writeMsgAndLog：把 dns.Msg 写回 ResponseWriter，失败记 E_NET 并递增 queryErr。
func writeMsgAndLog(w dns.ResponseWriter, st *State, m *dns.Msg) bool {
	// WriteMsg 由 miekg/dns 负责打包与 UDP/TCP 成帧
	if err := w.WriteMsg(m); err != nil {
		st.queryErr.Add(1)
		st.log.emit(logFields{level: "ERROR", event: "dns.error", rc: 2,
			msg: "DNS write failed", errStr: "E_NET: " + err.Error(), remote: w.RemoteAddr()})
		return false
	}
	return true
}

// handle：权威查询主入口；输入 w（响应写接口）与 req（请求报文），无返回值，全部结果写回网络与日志。
func handle(w dns.ResponseWriter, req *dns.Msg) {
	// 取共享状态与调用开始时间，统计耗时与远端地址
	st, started, remote := g_state, time.Now(), w.RemoteAddr()
	st.qTotal.Add(1)
	// 空请求无事务 ID 可回，直接计数并记错误
	if req == nil {
		st.frameErr.Add(1)
		st.log.emit(logFields{level: "ERROR", event: "dns.frame", rc: 3, remote: remote,
			msg: "rejected: nil request", errStr: "E_FRAME: nil DNS message"})
		return
	}
	// 只接受单问题报文，否则回 FORMERR 并记 E_FRAME
	if len(req.Question) != 1 {
		st.frameErr.Add(1)
		st.log.emit(logFields{level: "ERROR", event: "dns.frame", rc: 3, remote: remote,
			msg: "rejected: expected exactly one question", errStr: "E_FRAME: bad question section"})
		m := new(dns.Msg)
		m.SetRcode(req, dns.RcodeFormatError)
		_ = w.WriteMsg(m)
		return
	}
	q := req.Question[0]
	// 解析 <seq>.<session>.<DNS_DOMAIN>；非法子域统一回 NXDOMAIN 并计数
	seq, session, err := parseQueryName(q.Name, st.cfg.Domain)
	if err != nil {
		st.nxdomain.Add(1)
		m := new(dns.Msg)
		m.SetRcode(req, dns.RcodeNameError)
		m.Authoritative = true
		m.RecursionAvailable = false
		// 不附 SOA，避免解析器按 SOA 最小 TTL 做长时间负缓存
		writeMsgAndLog(w, st, m)
		st.log.emit(logFields{level: "WARN", event: "dns.nxdomain", rc: 1, remote: remote,
			msg: "unknown subdomain: " + q.Name, errStr: "E_NOT_FOUND: " + err.Error()})
		return
	}
	// 重复 seq 重传：直接回缓存应答，仅把事务 ID 改写为当前请求 ID
	if cached, ok := st.cacheGet(session, seq, q.Qtype); ok {
		st.cacheHit.Add(1)
		cached.Id = req.Id
		_ = w.WriteMsg(cached)
		nb := 0
		if len(cached.Answer) > 0 {
			nb = answerPayloadLen(cached.Answer[0])
		}
		st.log.emit(logFields{level: "INFO", event: "dns.cache.hit", session: session, rc: 0,
			msg: fmt.Sprintf("duplicate seq served from cache: seq=%d qtype=%d", seq, q.Qtype),
			remote: remote, bytes: &nb})
		return
	}
	// 构造应答；TXT 超 <MAX_TXT_BYTES> 时转 SERVFAIL 并记 E_FRAME
	resp, nbyte, err := buildResponse(req, st, seq, session)
	if err != nil {
		st.frameErr.Add(1)
		m := new(dns.Msg)
		m.SetRcode(req, dns.RcodeServerFailure)
		m.Authoritative = true
		writeMsgAndLog(w, st, m)
		ce, _ := err.(*cardError)
		st.log.emit(logFields{level: "ERROR", event: "dns.frame", session: session, rc: 3,
			msg: "answer build rejected", errStr: ce.Error(), remote: remote})
		return
	}
	// UDP 按 512/EDNS0/<MAX_UDP_DNS> 判定截断，TCP 发完整应答
	buf, truncated, err := packAnswer(resp, netOf(w), st.cfg.MaxUDPDNS, req)
	if err != nil {
		st.queryErr.Add(1)
		st.log.emit(logFields{level: "ERROR", event: "dns.error", session: session, rc: 2,
			msg: "answer pack failed", errStr: "E_INTERNAL: " + err.Error(), remote: remote})
		return
	}
	// 未截断的成功应答才入重传缓存
	if !truncated {
		st.cachePut(session, seq, q.Qtype, resp)
	} else {
		st.truncated.Add(1)
		nb := len(buf)
		st.log.emit(logFields{level: "WARN", event: "dns.truncated", session: session, rc: 0,
			msg: "UDP answer over limit; TC=1 set", remote: remote, bytes: &nb})
	}
	// 若 UDP 判定为截断，同步改写将发出的报文：置 TC=1 且清空 Answer
	if truncated {
		resp.Truncated = true
		resp.Answer = nil
	}
	// 写回报文并在成功时记 qtype 专属事件
	if !writeMsgAndLog(w, st, resp) {
		return
	}
	dur := int(time.Since(started).Milliseconds())
	st.log.emit(logFields{level: "INFO", event: qtypeEvent(q.Qtype), session: session, rc: 0,
		msg: fmt.Sprintf("answer built: seq=%d qtype=%d", seq, q.Qtype),
		remote: remote, bytes: &nbyte, duration: &dur})
}
```
条件：见卡头前提；`g_state` 必须在启动任何 `dns.Server` 之前完成初始化。
检测/噪声：`dns.nxdomain` 与 `dns.truncated` 为 `WARN`、`dns.frame`/`dns.error` 为 `ERROR`；与 NXDOMAIN 比例、UDP→TCP 切换和 TXT 长度分布观测直接对应。

### 14. UDP/TCP 双实例启动与优雅关停

本段用 `net.JoinHostPort(<DNS_BIND_IP>, <PORT>)` 同时启动 `Net: "udp"` 与 `Net: "tcp"` 两个 `dns.Server`，通过 `NotifyStartedFunc` 确认两者均已绑定后再等待信号；关停时依次 `Shutdown()` 并输出 `stats.snapshot` 与 `server.stop`。本段还包含 handler 使用的三个小辅助函数（传输类型、qtype 事件名、答案载荷长度）。

```go
// DNS权威服务端编解码.go 第 14/16 段：UDP/TCP 双实例启动与优雅关停
// netOf：从 ResponseWriter 的本地地址取传输网络名（"udp" 或 "tcp"），供截断判断使用。
func netOf(w dns.ResponseWriter) string {
	// 标准 dns.ResponseWriter 均提供 LocalAddr；极端缺失时按 UDP 保守处理
	if a := w.LocalAddr(); a != nil {
		return a.Network()
	}
	return "udp"
}

// qtypeEvent：把 qtype 映射为对应日志事件名，便于按记录类型筛选统计。
func qtypeEvent(qtype uint16) string {
	// 与配置小节声明的事件名集合保持一致
	switch qtype {
	case dns.TypeTXT:
		return "dns.txt"
	case dns.TypeA:
		return "dns.a"
	case dns.TypeAAAA:
		return "dns.aaaa"
	default:
		return "dns.other"
	}
}

// answerPayloadLen：从 RR 中提取载荷字节数（TXT 求和、A 为 4、AAAA 为 16），供缓存命中日志使用。
func answerPayloadLen(rr dns.RR) int {
	// 仅统计编码后的分片字节，不含 DNS 报文头与 RR 头
	switch v := rr.(type) {
	case *dns.TXT:
		n := 0
		for _, s := range v.Txt {
			n += len(s)
		}
		return n
	case *dns.A:
		return 4
	case *dns.AAAA:
		return 16
	default:
		return 0
	}
}

// mapServerErr：把绑定/服务异常映射为 D02 退出码与短码，权限拒绝归 E_PERM(4)，其余归 E_NET(2)。
func mapServerErr(err error) error {
	// Linux 绑定 53 端口无 CAP_NET_BIND_SERVICE 与 Windows 非管理员绑定特权端口均可能报权限错
	if errors.Is(err, syscall.EACCES) || strings.Contains(strings.ToLower(err.Error()), "permission denied") {
		return &cardError{4, "E_PERM", "bind port denied; use --dns-port 5353 in unprivileged lab"}
	}
	return &cardError{2, "E_NET", "DNS server bind/serve failed: " + err.Error()}
}

// startServers：启动 UDP 与 TCP 两个 dns.Server 并等待 NotifyStartedFunc；任一失败即返回映射错误。
func startServers(st *State) (*dns.Server, *dns.Server, error) {
	// 地址由 <DNS_BIND_IP> 与 <PORT> 组合，IPv6 由 JoinHostPort 自动加方括号
	addr := net.JoinHostPort(st.cfg.BindIP, strconv.Itoa(st.cfg.Port))
	started, errCh := make(chan struct{}, 2), make(chan error, 2)
	// 两个实例共用同一 handler 与内存状态，协议差异由 Net 字段决定
	udpSrv := &dns.Server{
		Addr: addr, Net: "udp", Handler: dns.HandlerFunc(handle),
		NotifyStartedFunc: func() { started <- struct{}{} },
	}
	tcpSrv := &dns.Server{
		Addr: addr, Net: "tcp", Handler: dns.HandlerFunc(handle),
		NotifyStartedFunc: func() { started <- struct{}{} },
	}
	// 分别拉起服务循环；ActivateAndServe 返回非 nil 时送 errCh
	for _, srv := range []*dns.Server{udpSrv, tcpSrv} {
		go func(s *dns.Server) { errCh <- s.ActivateAndServe() }(srv)
	}
	// 等待两份启动通知，超时 5 秒视为网络异常
	for n := 0; n < 2; {
		select {
		case <-started:
			n++
		case err := <-errCh:
			return nil, nil, mapServerErr(err)
		case <-time.After(5 * time.Second):
			return nil, nil, &cardError{2, "E_TIMEOUT", "DNS server startup timed out"}
		}
	}
	return udpSrv, tcpSrv, nil
}

// logStats：输出所有原子计数器的汇总快照，便于在关停时核对 TXT/A/AAAA、截断与 NXDOMAIN 比例。
func logStats(st *State) {
	// 仅在关停路径调用一次，计数为进程启动以来的累计值
	msg := fmt.Sprintf("query_total=%d txt=%d a=%d aaaa=%d other=%d cache_hit=%d truncated=%d nxdomain=%d frame_err=%d query_err=%d",
		st.qTotal.Load(), st.qTXT.Load(), st.qA.Load(), st.qAAAA.Load(), st.qOther.Load(),
		st.cacheHit.Load(), st.truncated.Load(), st.nxdomain.Load(), st.frameErr.Load(), st.queryErr.Load())
	st.log.emit(logFields{level: "INFO", event: "stats.snapshot", rc: 0, msg: msg})
}

// waitShutdown：等待 SIGINT/SIGTERM，依次关停 UDP/TCP 实例，写统计与 server.stop 事件。
func waitShutdown(udpSrv, tcpSrv *dns.Server, st *State) {
	// 信号通道缓冲 1，避免关停期间重复信号阻塞
	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, os.Interrupt, syscall.SIGTERM)
	<-sigCh
	signal.Stop(sigCh)
	// 两个实例分别 Shutdown；忽略关停过程错误，进程即将退出
	_ = udpSrv.Shutdown()
	_ = tcpSrv.Shutdown()
	// 汇总计数并写正常结束事件
	logStats(st)
	st.log.emit(logFields{level: "INFO", event: "server.stop", rc: 0, msg: "UDP/TCP authoritative servers stopped"})
}
```
条件：见卡头前提；绑定 53 端口需 root/Administrator，非特权靶场改用 `--dns-port 5353`。
检测/噪声：`server.start` 与 `stats.snapshot` 只反映本程序计数，不是系统遥测；`nxdomain`/`truncated` 计数对应解析器日志中的同名响应形态。

### 15. 离线自检与用法输出

本段 `runSelftest` 在不绑定端口、不发网络包、不写文件的前提下核对四层配置、查询名文法、base32 TXT 分片往返、4/16 字节 IP 往返与 UDP 截断逻辑；`usage` 只打印本卡选项与配置优先级，不解析配置、不启动监听。

```go
// DNS权威服务端编解码.go 第 15/16 段：离线自检与用法输出
// runSelftest：只读自检配置与编解码往返，不绑定端口、不发包、不写文件；失败返回 *cardError。
func runSelftest(cfg Config, st *State, log *Logger) error {
	// 1) TXT 往返：编码 ≤255 字节分片且解码后与输入完全一致
	chunks, err := encodeTXTChunks(st.taskPayload, cfg.MaxTxtBytes)
	if err != nil {
		return err
	}
	for _, s := range chunks {
		if len(s) > txtStringMax {
			return &cardError{3, "E_VERIFY", "TXT chunk exceeds 255 bytes"}
		}
	}
	plain, err := decodeTXTChunks(chunks)
	if err != nil || !bytes.Equal(plain, st.taskPayload) {
		return &cardError{3, "E_VERIFY", "TXT base32 round-trip mismatch"}
	}
	// 2) A/AAAA 往返：4 字节与 16 字节分片经 IPv4/IPv6 表示后应逐字节还原
	for seq := uint32(0); seq < 4; seq++ {
		b4 := fragmentAt(st.upstreamPayload, seq, 4)
		ip4, err := bytesToIPv4(b4)
		if err != nil {
			return err
		}
		got4, err := ipv4ToBytes(ip4)
		if err != nil || !bytes.Equal(got4, b4) {
			return &cardError{3, "E_VERIFY", "A 4-byte fragment round-trip mismatch"}
		}
		b16 := fragmentAt(st.upstreamPayload, seq, 16)
		ip6, err := bytesToIPv6(b16)
		if err != nil {
			return err
		}
		got16, err := ipv6ToBytes(ip6)
		if err != nil || !bytes.Equal(got16, b16) {
			return &cardError{3, "E_VERIFY", "AAAA 16-byte fragment round-trip mismatch"}
		}
	}
	// 3) 查询名文法：合法名解析成功，越权域、非十六进制会话与非法 seq 均被拒绝
	good := "7.a1b2c3d4e5f60718." + cfg.Domain + "."
	if _, _, err := parseQueryName(good, cfg.Domain); err != nil {
		return &cardError{3, "E_VERIFY", "valid query name rejected"}
	}
	for _, bad := range []string{
		"7.a1b2c3d4e5f60718.other.test.",
		"7.A1B2C3D4E5F60718." + cfg.Domain + ".",
		"x.a1b2c3d4e5f60718." + cfg.Domain + ".",
		"1.2.7.a1b2c3d4e5f60718." + cfg.Domain + ".",
	} {
		if _, _, err := parseQueryName(bad, cfg.Domain); err == nil {
			return &cardError{3, "E_VERIFY", "invalid query name accepted"}
		}
	}
	// 4) 截断逻辑：构造大于 UDP 上限的 TXT 报文，确认 Pack 分支置 TC=1 且长度在上限内
	m := new(dns.Msg)
	q := dns.Question{Name: "1.a1b2c3d4e5f60718." + cfg.Domain + ".", Qtype: dns.TypeTXT, Qclass: dns.ClassINET}
	m.SetQuestion(q.Name, q.Qtype)
	big := &dns.TXT{Hdr: dns.RR_Header{Name: q.Name, Rrtype: dns.TypeTXT, Class: dns.ClassINET, Ttl: cfg.TTL}}
	for i := 0; i < 8; i++ {
		big.Txt = append(big.Txt, strings.Repeat("A", txtStringMax))
	}
	req := new(dns.Msg)
	req.SetQuestion(q.Name, q.Qtype)
	resp := new(dns.Msg)
	resp.SetReply(req)
	resp.Answer = []dns.RR{big}
	buf, truncated, err := packAnswer(resp, "udp", cfg.MaxUDPDNS, req)
	if err != nil || !truncated || len(buf) > udpLimitFor(req, cfg.MaxUDPDNS) {
		return &cardError{3, "E_VERIFY", "UDP truncation check failed"}
	}
	// 自检只读通过：输出摘要与 no_bind=1，不启动任何监听
	log.emit(logFields{level: "INFO", event: "selftest.ok", rc: 0,
		msg: fmt.Sprintf("selftest ok: domain=%s listen=%s:%d ttl=%d max_txt_bytes=%d max_udp_dns=%d no_bind=1",
			cfg.Domain, cfg.BindIP, cfg.Port, cfg.TTL, cfg.MaxTxtBytes, cfg.MaxUDPDNS)})
	fmt.Printf("selftest ok: domain=%s listen=%s:%d ttl=%d max_txt_bytes=%d max_udp_dns=%d no_bind=1\n",
		cfg.Domain, cfg.BindIP, cfg.Port, cfg.TTL, cfg.MaxTxtBytes, cfg.MaxUDPDNS)
	return nil
}

// usage：打印本卡选项与配置优先级，不解析配置、不启动监听。
func usage() {
	// 仅输出本地靶场用法，不含真实地址与外部服务
	fmt.Print("R-C2X-61 DNS authoritative TXT/A codec (lab only)\n")
	fmt.Print("  --config <path> [--dns-domain <domain>] [--dns-bind-ip <ip>] [--dns-port <port>]\n")
	fmt.Print("  [--dns-ttl <sec>] [--max-txt-bytes <n>] [--max-udp-dns <n>] [--log-level <level>]\n")
	fmt.Print("  [--task-file <path>] [--upstream-file <path>] [--selftest] [--help]\n")
	fmt.Print("priority: CLI > CSKF_* env > JSON > compile defaults; defaults: lab.test 127.0.0.1:53\n")
}

```
条件：见卡头前提；`--selftest` 只读、不绑定端口、不发网络包、不写文件。
检测/噪声：`selftest.ok` 为本程序自产事件；无独立系统遥测。

### 16. run 编排与 main 入口

本段 `run` 按 D02 第 3.2 节顺序完成命令行、JSON、环境变量与默认宏合并，校验后启动 UDP/TCP 双实例或执行自检；`main` 把 `cardError` 的退出码（0–4）交给 `os.Exit`。

```go
// DNS权威服务端编解码.go 第 16/16 段：run 编排与 main 入口
// run：按 D02 第 3.2 节完成命令行、JSON、环境变量与默认宏合并，校验后启动双实例或执行自检。
// 返回进程退出码 0–4；所有受控失败经 log.fatalErr 输出单行 JSON Lines。
func run(args []string) int {
	// 先建 INFO 级日志器，确保配置解析阶段的错误也能按 D02 格式输出
	log := newLogger(defaultLogLevel, os.Stderr)
	cfg := defaultConfig()
	// 1) 命令行层
	if err := parseArgs(args, &cfg); err != nil {
		ce, _ := err.(*cardError)
		log.fatalErr(ce)
		return ce.code
	}
	if cfg.Help {
		usage()
		return 0
	}
	// 2) JSON 文件层：默认路径缺失跳过，显式路径缺失退出 1
	raw, err := loadJSONObject(cfg.ConfigPath, cfg.ConfigExplicit)
	if err != nil {
		log.fatalErr(err.(*cardError))
		return err.(*cardError).code
	}
	unknownKeys := 0
	if raw != nil {
		unknownKeys, err = applyJSON(&cfg, raw)
		if err != nil {
			log.fatalErr(err.(*cardError))
			return err.(*cardError).code
		}
	}
	// 3) 环境变量层与最终取值范围校验
	if err := applyEnv(&cfg); err != nil {
		log.fatalErr(err.(*cardError))
		return err.(*cardError).code
	}
	if err := validateConfig(&cfg); err != nil {
		log.fatalErr(err.(*cardError))
		return err.(*cardError).code
	}
	// 合并完成后按最终 <LOG_LEVEL> 重建日志器
	log = newLogger(cfg.LogLevel, os.Stderr)
	if unknownKeys > 0 {
		// D02 第 3.1 节：未知字段可忽略，仅在 WARN 记次数，不打印字段值
		log.emit(logFields{level: "WARN", event: "config.unknown", rc: 0,
			msg: fmt.Sprintf("ignored %d unknown JSON fields", unknownKeys)})
	}
	// 记录合并结果，不含任务字节、上行分片或真实凭据
	log.emit(logFields{level: "INFO", event: "config.loaded", rc: 0,
		msg: fmt.Sprintf("config loaded: domain=%s listen=%s:%d ttl=%d max_txt_bytes=%d max_udp_dns=%d",
			cfg.Domain, cfg.BindIP, cfg.Port, cfg.TTL, cfg.MaxTxtBytes, cfg.MaxUDPDNS)})
	// 构造内存状态并安装到全局 handler 上下文
	st, err := newState(cfg, log)
	if err != nil {
		log.fatalErr(err.(*cardError))
		return err.(*cardError).code
	}
	g_state = st
	// 自检路径不绑定端口，直接返回
	if cfg.Selftest {
		if err := runSelftest(cfg, st, log); err != nil {
			log.fatalErr(err.(*cardError))
			return err.(*cardError).code
		}
		return 0
	}
	// 启动 UDP/TCP 双实例并等待信号优雅关停
	udpSrv, tcpSrv, err := startServers(st)
	if err != nil {
		log.fatalErr(err.(*cardError))
		return err.(*cardError).code
	}
	log.emit(logFields{level: "INFO", event: "server.start", rc: 0,
		msg: fmt.Sprintf("UDP/TCP authoritative servers listening on %s:%d", cfg.BindIP, cfg.Port)})
	waitShutdown(udpSrv, tcpSrv, st)
	return 0
}

// main：程序入口；把 run 返回的 D02 退出码交给 os.Exit。
func main() {
	// 所有日志与错误分类在 run 内完成，main 只负责进程退出状态
	os.Exit(run(os.Args[1:]))
}
```
条件：见卡头前提；`--selftest` 不进入服务启动路径；UDP/TCP 双实例须在 `g_state` 初始化后启动。
检测/噪声：`config.loaded`、`server.start`、`server.stop` 与 `stats.snapshot` 为本程序自产事件；`fatal` 按 D02 退出码分类输出，不写载荷或真实地址。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `-h` | 打印用法与配置优先级，不解析配置、不绑定端口 | 0 | `E_OK` |
| `--selftest` | 只读完成四层配置合并与校验、TXT base32 分片往返、A/AAAA 4/16 字节往返、查询名文法正反例与 UDP 截断断言；`stdout` 输出 `selftest ok: ... no_bind=1`；不绑定端口、不发网络包、不写文件 | 0 | `E_OK`（`config.loaded`、`selftest.ok`） |
| 合法 `<seq>.<session>.<DNS_DOMAIN>` 的 TXT 查询 | 回 `NOERROR` + 1 条 `dns.TXT`（base32 无填充，每串 ≤255 字节、按序拼接，总长 ≤`<MAX_TXT_BYTES>`），TTL 固定 `<DNS_TTL>`；`Authoritative=true`、`RecursionAvailable=false` | 0（服务持续运行） | `E_OK`（`dns.txt`；`bytes` 为编码后字节数） |
| 合法查询名的 A / AAAA 查询 | 分别回 4 字节 IPv4 / 16 字节 IPv6 上行分片，TTL 固定 `<DNS_TTL>`；两种 qtype 共用同一分片序列的不同宽度视图 | 0（服务持续运行） | `E_OK`（`dns.a` / `dns.aaaa`，`bytes` 为 4 或 16） |
| 同一 `(session, seq, qtype)` 重复到达（重传） | 直接回缓存应答并把 `Id` 改写为当前请求 ID；缓存按 `<DNS_TTL>` 过期、上限 4096 条；TC 应答与 NXDOMAIN 不缓存 | 0（服务持续运行） | `E_OK`（`dns.cache.hit`，`cache_hit_total` 递增） |
| UDP 应答包长 >512 字节（无 EDNS0）或 >`<MAX_UDP_DNS>`（含 EDNS0 通告更小值） | 置 `TC=1` 并清空 `Answer`，客户端改走 TCP 取得完整 TXT；TCP 实例不受 512 限制，回完整应答 | 0（服务持续运行） | `E_OK`（`dns.truncated` WARN；`truncated_total` 递增） |
| 未知子域、越权域、非法 `<seq>` 或非法 `<session>` | 回 `NXDOMAIN`（`Authoritative=true`、不附 SOA），计 `nxdomain_total`；不递归转发 | 0（服务持续运行） | `E_NOT_FOUND`（`dns.nxdomain` WARN，日志 `rc=1`） |
| 任务字节 base32 编码后超过 `<MAX_TXT_BYTES>` | 不截断任务内容，回 `SERVFAIL`，计 `frame_err_total` | 0（服务持续运行） | `E_FRAME`（`dns.frame` ERROR，`rc=3`） |
| 非单问题报文或空请求 | 单问题检查失败回 `FORMERR`；`req == nil` 直接丢弃并计数 | 0（服务持续运行） | `E_FRAME`（`dns.frame` ERROR，`rc=3`） |
| 不支持的 qtype（如 MX/SRV） | 回 `NOTIMP`，计 `qOther` | 0（服务持续运行） | `E_OK`（`dns.other`） |
| SIGINT / SIGTERM | 依次 `Shutdown()` UDP/TCP 双实例，输出 `stats.snapshot` 与 `server.stop` | 0 | `E_OK` |
| 未知参数、缺值、显式 `--config` 缺失、域名/IP/端口/TTL/上限/日志级别非法、载荷文件为空或超限 | 启动前拒绝，不绑定端口 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符、`CSKF_*` 数值解析失败、自检编解码往返不一致 | 合并或自检阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 绑定 `<DNS_BIND_IP>:<PORT>` 被拒（如无特权绑定 53） | 启动失败，提示在靶场用 `--dns-port 5353`；非特权场景改用高端口并在本机解析器指向该端口 | 4 | `E_PERM`（`fatal`） |
| 配置文件或 `--task-file`/`--upstream-file` 读取被拒 | 启动前拒绝 | 4 | `E_PERM`（`fatal`） |
| 非权限类绑定失败、启动等待超时、`w.WriteMsg` 失败 | 返回网络错误退出码 | 2 | `E_NET` / `E_INTERNAL` / `E_TIMEOUT`（`fatal` 或 `dns.error`） |

D02/D03/D04 口径说明：本卡按清单行实现 DNS 权威侧 `<seq>.<session>.<DNS_DOMAIN>` 与 TXT/A/AAAA 编解码，不使用 D04 的 HTTP `/register`/`/poll`/`/result` 与 `<AUTH_TOKEN>`；`session_id` 仍沿用 D02 `^[0-9a-f]{16}$` 格式，任务与上行分片只在内存与本地只读演示文件中，不落盘、不执行。日志 `rc` 取 D02 第 5.1 节分类值，NXDOMAIN 记 `E_NOT_FOUND`（1）、TXT 超限记 `E_FRAME`（3）、绑定拒绝记 `E_PERM`（4）。

## 对应检测观测

以下观测点按清单行与库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 1、2.1、3.3、3.4 节整理，并衔接 [区分 DNS NXDOMAIN 响应与未见响应](../../../DNS解析/区分 DNS NXDOMAIN 响应与未见响应.md)、[DNS 报文解析与 DNSSEC 校验边界检测映射](../../../DNS解析/DNS报文解析与DNSSEC校验边界/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。本卡仅做文档核对，未在实机采集事件；规则名与阈值**写卡时回填**。

- **查询频率与子域长度/熵**：客户端按固定周期查询 `<seq>.<session>.<DNS_DOMAIN>`，子域由 10 位以内十进制序号 + 16 位十六进制会话串组成，长度稳定、字符集受限且相邻 seq 单调递增，单标签熵低于随机 hex 隧道但与正常业务域名明显不同。Zeek `dns.log` 可记录 `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`proto`、`query`、`qtype_name`、`rcode_name`、`TTLs`、`answers`、`Z`（应答字节数）；按 `query` 后缀聚合可算出查询频率、子域标签长度分布与字符熵。Suricata 可用 `dns.query` 配合 pcre 匹配 `<16位hex>.<自建域>` 结构（示例方向见 C2 检测映射第 2.1 节 hex 子域规则，需按本卡域名与标签结构改写）。单一长子域或高熵在合法 CDN/验证码域名中也会出现，需结合 `qtype` 组合、周期性与进程归因降低误报。对应规则名与阈值**写卡时回填**。
- **TXT 长度分布与多串拼接**：服务端 TXT 应答由 255 字节整串加一个余数串构成，编码后总长受 `<MAX_TXT_BYTES>` 上限约束（默认 1024），因此在 `dns.log` 的 `answers`/`TTLs` 与抓包 TXT RDATA 中可见「255、255、…、余数」的高度规律长度分布；base32 无填充使字符集固定为 `A–Z2–7`、无 `=`。解析器若仅记录查询名而不记录应答内容会漏掉该特征，需在权威侧或镜像侧保留完整应答（见 C2 检测映射第 3.4 节盲区说明）；`dns.truncated` 出现时 UDP 侧只看到 `TC=1` 短应答，完整 TXT 在随后的 TCP 53 流中。对应规则名与阈值**写卡时回填**。
- **A/AAAA 应答 IP 模式与 UDP→TCP 切换**：A 应答 IP 的 4 个字节直接是上行分片原始字节，AAAA 为 16 字节，随 seq 变化呈非连续、与业务无关的随机外观；C2 检测映射第 2.1 节记录的 dnscat2「序号+长度+padding」模式可作对照，但本卡没有固定首字节序号，需用「同一会话 A/AAAA IP 彼此无子网关系 + 与 TXT 查询同域同周期」联合判定。UDP 超过 512/`<MAX_UDP_DNS>` 时置 `TC=1` 引导客户端改走 TCP，可在 `conn.log` 中看到同一 `id.orig_h` 先 UDP/53 后 TCP/53，且 UDP `resp_bytes` 很小、TCP `resp_bytes` 明显更大；结合 `uid` 与时间戳对齐（见 [用 Zeek uid 回查同一连接的 DNS 事务](../../../DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md)）。对应规则名与阈值**写卡时回填**。
- **NXDOMAIN 比例、低 TTL 与重复 seq**：未知子域与非法标签统一回 NXDOMAIN 并计 `nxdomain_total`，权威日志与 `dns.log` 的 `rcode_name=NXDOMAIN` 比例随之升高；所有成功应答 RR 的 `TTLs` 恒为 `<DNS_TTL>`（默认 60 秒），明显短于正常权威域常见 TTL，且重传 seq 返回完全相同应答（仅 DNS 事务 ID 变化）。正常解析失败也会产生 NXDOMAIN，需按同一 `<DNS_DOMAIN>` 后缀与客户端进程区分误报。对应规则名与阈值**写卡时回填**。
- **客户端 Sysmon 22 与进程归因**：Windows 客户端侧 Sysmon 事件 ID 22（DnsQuery）记录 `QueryName`、`QueryResults`、`Image`、`ProcessId`、`ProcessGuid`，可把 `<seq>.<session>.<DNS_DOMAIN>` 的查询归因到发起进程；结合事件 ID 3（NetworkConnect，默认禁用，需按 53 端口选择性开启）的 `DestinationIp`、`DestinationPort`、`Protocol` 与事件 ID 1（ProcessCreate）、7（ImageLoad）确认进程链。字段说明见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)；若客户端直接查询本地回环解析器而非系统 DNS API，Sysmon 22 可能不覆盖，需以解析器日志与网络连接事件兜底。本卡未在实机采集，事件字段以目标 Windows 版本 manifest 为准。
- **解析器与权威日志**：递归解析器日志可见同一来源 IP 对单一权威后缀的高频 TXT/A/AAAA 查询、固定低 TTL 与 NXDOMAIN 峰值；自建权威侧除本程序 `stats.snapshot` 外，可对照 `dns.log` 与 `conn.log` 的 `proto=udp/tcp`、`id.resp_p=53` 统计。日志前提、覆盖范围与误报条件按 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 1、3.4 节核对。
- **ATT&CK 回填**：`T1071.004`（Application Layer Protocol: DNS，命令与控制战术，<https://attack.mitre.org/techniques/T1071.004/>）对应本卡的 DNS 控制通道；库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.1 节。库内该卡专属的成品检测规则与规则名**写卡时回填**。

## 清理与回滚

- 停止服务：前台按 Ctrl+C 或发送 `SIGTERM`，程序依次 `Shutdown()` UDP/TCP 两个 `dns.Server`，写出 `stats.snapshot` 与 `server.stop` 后退出 0；确认无残留进程（Linux `ps`、Windows `tasklist`），不触碰系统解析服务或第三方进程。
- 回滚解析器与防火墙：删除隔离靶场中为 `<DNS_DOMAIN>` 配置的本机解析器转发/存根区域（例如 Windows `dnscmd` 自建区域或 Linux 本地解析器的.test 转发项），恢复测试前的 `resolv.conf`、DNS 服务配置与 UDP/TCP 53 入站防火墙规则；用 `dig @<DNS_BIND_IP> -p <PORT> <DNS_DOMAIN> TXT` 复验不再由本程序应答，或确认端口连接被拒。
- 删除临时文件：删除编译产物 `DNS权威服务端编解码`、工作目录临时 `go.mod`/`go.sum`、临时 `cskf.json`、重定向的 `stderr` 日志及 `--task-file`/`--upstream-file` 测试文件；确认仓库内只保留本卡 Markdown，不含二进制、日志、真实凭据与配置残留。
- 清除环境变量：Bash `unset CSKF_DOMAIN CSKF_LISTEN_HOST CSKF_PORT CSKF_DNS_TTL CSKF_MAX_TXT_BYTES CSKF_MAX_UDP_DNS CSKF_LOG_LEVEL CSKF_CONFIG CSKF_TASK_FILE CSKF_UPSTREAM_FILE`；PowerShell `Remove-Item Env:CSKF_*` 按实际设置项逐个删除；新开会话复验 `CSKF_*` 为空。
- 复验静默路径：无监听时向 `<DNS_BIND_IP>:<PORT>` 发起 UDP/TCP 查询应超时或被拒；`./DNS权威服务端编解码 --selftest` 退出 0 且不产生监听；库内相对链接逐条可打开，客户端采集配置恢复测试前状态。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡卡头 7 字段、代码单元分段、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层配置注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-61 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（目录导航；本次按限制只写卡文件，未改 README 与交接表）。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：信封字段与短码口径；本卡为 DNS 传输层编解码，未复用 HTTP 信封。
- [R-C2X-04 Sliver DNS 标签编码与分片](../sliver/DNS标签编码与分片.md)：客户端标签编码与分片重组的对照卡。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[区分 DNS NXDOMAIN 响应与未见响应](../../../DNS解析/区分 DNS NXDOMAIN 响应与未见响应.md)、[DNS 报文解析与 DNSSEC 校验边界检测映射](../../../DNS解析/DNS报文解析与DNSSEC校验边界/检测映射.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../../DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测与清理衔接资料，仅作相对链接，未复制其内容。

### 官方文档与标准

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| RFC 1035（Domain Names - Implementation and Specification） | <https://www.rfc-editor.org/rfc/rfc1035> | §2.3.4、§3.2.1、§3.3.14：FQDN ≤255 字节、标签 ≤63 字节、TXT 单 character-string ≤255 字节、UDP 报文 512 字节基线与 `TC` 截断位 |
| RFC 6891（Extension Mechanisms for DNS, EDNS0） | <https://www.rfc-editor.org/rfc/rfc6891> | OPT 伪记录与通告 UDP payload 尺寸，决定 UDP 应答上限 |
| RFC 4648（The Base16, Base32, and Base64 Data Encodings） | <https://www.rfc-editor.org/rfc/rfc4648> | §6：base32 字母表与无填充编码口径 |
| RFC 2308（Negative Caching of DNS Queries） | <https://www.rfc-editor.org/rfc/rfc2308> | NXDOMAIN 负缓存依赖 SOA 最小 TTL；本卡不附 SOA 以减少负缓存 |
| miekg/dns 文档与源码 | <https://pkg.go.dev/github.com/miekg/dns> | v1.1.x：`dns.Server`、`dns.HandlerFunc`、`dns.Msg.IsEdns0`、`dns.Msg.Pack`、`dns.TXT`/`dns.A`/`dns.AAAA` 与 `NotifyStartedFunc` |
| Go Documentation | <https://pkg.go.dev/encoding/base32>、<https://pkg.go.dev/encoding/json> | Go 1.21+：`base32.StdEncoding.WithPadding(base32.NoPadding)`、`json.Decoder.Token` |
| Microsoft Learn：Sysmon 事件 / Sysinternals Sysmon | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events>、<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 ID 22（DnsQuery）与 ID 3（NetworkConnect）字段 |
| MITRE ATT&CK：T1071.004 | <https://attack.mitre.org/techniques/T1071.004/> | Application Layer Protocol: DNS（命令与控制） |

### 许可

本卡正文与 Go 源码为项目原创内容，采用 MIT 许可（项目补写）。RFC 归 IETF、MITRE ATT&CK 归 The MITRE Corporation、Go 与 `github.com/miekg/dns` 归各自发布方、Sysmon 文档归 Microsoft，仅作出处标注，未复制其正文或代码。示例中的时间戳、会话 ID、端口、域名与演示分片均为虚构或运行时派生；文中不含真实 C2 地址、凭据、令牌与密钥。
取得日期：2026-12-23。
