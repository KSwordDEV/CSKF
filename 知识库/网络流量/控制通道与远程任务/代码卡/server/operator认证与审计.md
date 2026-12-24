# operator 认证与审计（服务端补缺）

语言/运行时：Go 1.22+ 标准库 `net/http`、`crypto/hmac`、`crypto/sha256`、`crypto/subtle`、`encoding/json`、`flag` ｜ 平台与架构：Linux/Windows amd64/arm64 服务端（仅回环或隔离靶场私网监听） ｜ 依赖与版本：Go 1.22+（无第三方模块）、OpenSSL 3.x（仅本地生成令牌与自签实验证书） ｜ 前提与权限：仅已授权隔离靶场；持有 `<OPERATOR_TOKEN>` 与 `<AUTH_TOKEN>`（均 16–256 字符，字符集 `[A-Za-z0-9._~-]`，互不相同的值；两者不同时操作员令牌不接受植入体令牌）；自签证书文件权限仅服务端进程可读 ｜ 动作：校验 `<OPERATOR_TOKEN>` 静态令牌或本服务签发的 HMAC-SHA256 会话令牌（`ops1.<载荷>.<签名>`），包装 `/api/*` 与 `<URI>/operator/*` 鉴权中间件，把每次操作员动作按 D02 字段加扩展字段写入 JSON Lines 审计文件并提供过滤回放查询 ｜ 占位符：`<OPERATOR_TOKEN>`、`<AUTH_TOKEN>`、`<C2_HOST>`、`<C2_PORT>`、`<LISTEN_HOST>`、`<URI>`、`<TLS_CERT>`、`<TLS_KEY>`、`<TLS_CA>`、`<SESSION_ID>`、`<TASK_ID>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出隔离靶场自研 C2 服务端的操作员身份认证、操作端接口鉴权中间件与操作审计回放组件，源码为单文件 Go 程序 `operator认证审计.go`。审计与令牌规则对照 [API契约](API契约.md)（R-C2X-D04，下称 D04）第 1.4、1.6、1.7 节、[协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03，下称 D03）信封格式与 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02，下称 D02）第 2、4、5 节。D04 第 1.4、7 节规定 v1 操作端接口位于 `<URI>/operator/*` 并与植入端共用 `<AUTH_TOKEN>`，同时明确允许后续拆分为独立 `<OPERATOR_TOKEN>` 而保持路径与字段不变；本卡落实这一拆分扩展，并额外兼容 [操作端命令行](../implant/操作端命令行.md)（R-C2X-145，下称 145）使用的 `/api/*` 命名空间（默认 `/api`），路径映射见下表。

程序只实现操作员认证、会话签发/吊销、审计落盘与回放查询以及用于验证中间件的最小桩路由（会话列表、任务入队形状演示、植入端令牌隔离演示），**不实现完整任务队列与租约状态机**：完整状态机与持久化见同目录 [多会话并发与重启恢复](多会话并发与重启恢复.md)，限流与 `?wait=` 长轮询见 [会话与令牌限流](会话与令牌限流.md)，最小 HTTP 基线见 [自研HTTPC2服务端](自研HTTPC2服务端.md)。本卡不执行任何系统命令、不连接外部主机、不提供 `0.0.0.0` 通配监听，令牌只从环境变量或未入库 JSON 配置文件读取，不写进日志、响应体或命令行参数（避免 `ps` 与命令历史泄露）。服务仅通过 `ListenAndServeTLS` 提供 HTTPS，`WriteTimeout` 设为 40 秒以兼容长轮询外层超时约束。

本卡证据状态为 `文档核对`：代码按 D04/D03/D02 规范自写；写卡过程中曾把全部代码段拼回单文件在临时目录用 Go 工具链离线编译并执行 `--selftest`（进程内 `httptest.ResponseRecorder` 与临时目录，退出码 0），但**未**在隔离靶场部署服务端、未与真实植入端或 145 客户端跑联调链路、未采集 Sysmon/Zeek 实机日志，故不标为 `靶场实测`，卡内只给出预期自检字符串而不伪造靶场运行输出。

## 路径、令牌角色与错误码约定

| 路径范围 | 接受的凭据 | 拒绝 `<AUTH_TOKEN>` 的情形 | 失败响应 |
| --- | --- | --- | --- |
| `<URI>/healthz`（或 `/healthz`） | 无（存活检查） | — | 始终 200 `{"status":"ok"}` |
| `POST /api/session` | 仅 `<OPERATOR_TOKEN>` 静态令牌 | 是 | `401` + `WWW-Authenticate` + `error` 信封 `E_AUTH` |
| `DELETE /api/session` | 已签发的 `ops1.` 会话令牌 | 是 | 同上；成功返回 200 `{"revoked":true}` |
| `GET /api/audit` | `<OPERATOR_TOKEN>` 或有效 `ops1.` 会话 | 是 | `401 E_AUTH` 或参数越界 `400 E_ARG` |
| `/api/*` 其余路由（如 145 的 `/api/sessions`、`/api/tasks`） | `<OPERATOR_TOKEN>` 或 `ops1.` 会话 | 当 `<OPERATOR_TOKEN>` 非空且与 `<AUTH_TOKEN>` 不同时拒绝 | `401 E_AUTH`，`result="denied"` 入审计 |
| `<URI>/operator/*` | `<OPERATOR_TOKEN>`、`ops1.` 会话；`allowLegacy` 兼容 `<AUTH_TOKEN>` | 否（D04 v1 兼容） | `401 E_AUTH` 带 `WWW-Authenticate` |
| `<URI>/register`、`/poll`、`/result`（或 `/register` 等无 `<URI>` 别名） | 仅 `<AUTH_TOKEN>` | 植入端角色不接受操作员令牌 | `401 E_AUTH` |
| 其他未受管路径 | 不进入鉴权与审计包装，直接由中间件外层拦截 | — | 返回 `404 E_NOT_FOUND`（`error` 信封） |

会话令牌采用无状态签名加服务端吊销表结构：`payload` 为 `{"sub":<操作员名>,"jti":<16位hex>,"iat":<秒>,"exp":<秒>}` 的 Base64url（无填充）编码，签名是 `HMAC-SHA256(deriveSessionKey(<OPERATOR_TOKEN>), payload段)` 的 Base64url 编码，拼接为 `ops1.<payload>.<sig>`。`deriveSessionKey` 用固定域分隔标签对 `<OPERATOR_TOKEN>` 再做一次 HMAC 派生签名子密钥，避免直接拿静态令牌充当签名密钥。默认签发 TTL 为 30 分钟；验证时先用 `hmac.Equal` 比较签名，再校验 `exp`/`iat` 窗口（允许 30 秒时钟偏移）并检查内存吊销表 `jti`。`ops1.` 令牌由字母数字、`.`、`-`、`_` 组成，符合 Bearer 字符集，可直接放在 `Authorization: Bearer` 头里。

## 审计字段与回放查询约定

每次经过操作员中间件的请求（含被 401 拒绝的请求）写一条 JSON Lines（UTF-8 无 BOM，单行 ≤4 KiB，文件权限 `0600`），字段同时满足 D02 第 4 节与本任务要求的五项核心要素：

- 时间与基础日志字段（D02 强制）：`ts`（RFC 3339 UTC 毫秒字符串，以 `Z` 结尾）、`level`（成功 `INFO`、拒绝 `WARN`、服务端错误 `ERROR`）、`component`（固定 `"server"`）、`event`（固定 `"operator.audit"`）、`session_id`（请求涉及的植入端 16 位十六进制会话号或 `""`）、`task_id`（请求涉及的 `tid` 或 `""`）、`rc`（0–4 分类值）、`msg`（单行 ≤256 字符摘要）。
- 操作审计扩展字段（本卡声明）：`operator`（操作员身份名；静态令牌及 v1 兼容 `<AUTH_TOKEN>` 均为配置的操作员名，鉴权失败为空串 `""`）、`operator_session`（会话令牌的 `jti`；静态/兼容令牌记 `"static"`，未认证失败记 `"unauthenticated"`）、`action`（规范化动作名，如 `operator.session.issue`、`operator.session.revoke`、`operator.audit.read`、`operator.task.enqueue`、`http.get`）、`result`（三值之一：`ok`、`denied`、`error`）、`http_status`、`request_id`（16 位小写十六进制随机 ID）、`remote_addr`（TCP 对端地址，不信 `X-Forwarded-For`）、`duration_ms`（整数毫秒），可选 `err`（非成功时的原因摘要或 `WARN access_token query parameter ignored`）。
- 审计记录绝不写入 `Authorization` 头、`<OPERATOR_TOKEN>`、`<AUTH_TOKEN>`、`ops1.` 会话令牌原文或请求体口令；读取 JSONL 回放时逐行解析，损坏行返回错误而不静默伪造。
- 回放接口 `GET /api/audit` 支持查询参数 `operator`、`session`（同时匹配 `operator_session` 与 `session_id`）、`action`、`result`（仅 `ok`/`denied`/`error`）、`from_ms`、`to_ms`（Unix 毫秒闭区间）与 `limit`（1–1000，默认 200）；结果按时间正序返回为 `{"v":1,"count":n,"events":[...]}`。非法 `result`/`from_ms`/`to_ms`/`limit` 或 `from_ms > to_ms` 返回 `400 E_ARG`。
- 落盘策略与已知简化：每次追加在锁内执行「打开（`O_APPEND|O_CREATE|O_WRONLY`，权限 `0600`）→ 写单行 → `Close`」，Windows 上查询回放不持有长期文件句柄；审计写在业务响应生成之后，本教学实现忽略追加错误（`_ = m.audit.append(ev)`），不阻塞也不篡改已算出的响应。若靶场要求严格“无审计不执行”，应在生产化改造中把 `writeAudit` 改为先写预审计或检查追加返回值并触发告警。

145 操作端路径与本卡/D04 的路径映射如下，接入真实任务队列时只需在中间件 `route` 中替换演示桩为共享存储调用：

| 145（`../implant/操作端命令行.md`）路径 | D04 标准路径 | 方法 | 本卡中间件处理 |
| --- | --- | --- | --- |
| `GET /api/sessions` | `GET <URI>/operator/sessions` | GET | 鉴权 + 审计后返回 `{"sessions":[...]}` 桩 |
| `POST /api/tasks` | `POST <URI>/operator/tasks` | POST | 校验 `sid`/`command` 后回 `201 {"tid","state":"pending"}` 形状（演示 tid，未入持久队列） |
| `GET /api/tasks/<TASK_ID>` | `GET <URI>/operator/tasks/<TASK_ID>` | GET | 演示桩返回 `404 E_NOT_FOUND`（无持久任务表） |
| `GET /api/logs` | 本卡扩展 `GET /api/audit` | GET | 过滤回放 JSONL 审计事件 |

## 配置注入、占位符与退出码

配置合并顺序为「内置默认 → JSON 配置文件（`--config` 或 `CSKF_CONFIG`）→ `CSKF_*` 环境变量 → 显式传入的命令行参数」，与 D02 第 2.1 节一致。`<OPERATOR_TOKEN>` 是用户点名且 D04 第 7 节预留拆分的占位符，但尚未列入 D02 第 2.2 节固定表；本卡按同一规则补充配置字段 `operator_token` 与环境变量 `CSKF_OPERATOR_TOKEN`（跨卡登记到 D02 属后续合并动作，不在本任务写范围内）。同理 `operator_name`（`CSKF_OPERATOR_NAME` / `--operator-name`）默认 `lab-operator`，`log_file`（`CSKF_LOG_FILE` / `--audit-file`）默认 `./out/operator-audit.jsonl`。

| 占位符 / 配置字段 | JSON 字段 | 环境变量 | 命令行参数 | 约束与默认值 |
| --- | --- | --- | --- | --- |
| `<OPERATOR_TOKEN>` | `operator_token` | `CSKF_OPERATOR_TOKEN` | 不提供（防进程列表泄露） | 必填，16–256 字符 `[A-Za-z0-9._~-]`；JSON 配置文件也不建议提交，仅允许未入库本地文件 |
| `<AUTH_TOKEN>` | `auth_token` | `CSKF_AUTH_TOKEN` | 不提供 | 必填，植入端令牌，与操作员令牌分离 |
| `<LISTEN_HOST>` | `listen_host` | `CSKF_LISTEN_HOST` | `--listen-host` | 默认 `127.0.0.1`，只允许回环、RFC1918 私网或文档示例 IP |
| `<C2_PORT>` | `port`（字段 `c2_port`） | `CSKF_C2_PORT` | `--port` | 默认 `8443`，范围 1–65535；配置键为 `c2_port` |
| `<URI>` | `uri` | `CSKF_URI` | `--uri` | 默认 `/api/v1`，须以 `/` 开头且不以 `/` 结尾 |
| `<TLS_CERT>` / `<TLS_KEY>` | `tls_cert` / `tls_key` | `CSKF_TLS_CERT` / `CSKF_TLS_KEY` | `--tls-cert` / `--tls-key` | 非 `--selftest` 时必填且文件存在 |

`--selftest` 与正常服务模式退出码遵循 D02：成功 `0`（`E_OK`）；参数或配置非法 `1`（`E_ARG`）或 `3`（`E_VERIFY`/`E_JSON`，按构造错误类别）；TLS 监听启动失败 `2`（`E_NET`）或权限不足 `4`（`E_PERM`）；自检断言失败返回对应错误的 `rc`（一般 `3`）。HTTP 错误统一映射 D04 第 1.6 节：`E_AUTH`/`E_PERM` → 401（必带 `WWW-Authenticate: Bearer realm="cskf"`，持错令牌时追加 `, error="invalid_token"`）、`E_ARG`/`E_JSON`/`E_TYPE` → 400、`E_NOT_FOUND` → 404、`E_INTERNAL` → 503；错误响应体一律为 D03 `error` 信封。

构建：在隔离靶场临时目录把第 1–9 段代码块按顺序拼合（去掉每块首行 `第 n/9 段` 标注注释）保存为 UTF-8 无 BOM 的 `operator认证审计.go`，执行 `go build -o opauth operator认证审计.go`（Go 1.22+ 纯标准库，无需联网拉模块；编译产物不提交仓库）。

校验：先执行 `gofmt -l operator认证审计.go`（预期无输出）；再在临时 shell 注入两个不同的随机 `<OPERATOR_TOKEN>` 与 `<AUTH_TOKEN>`（如 PowerShell `$env:CSKF_OPERATOR_TOKEN="<OPERATOR_TOKEN>"` 等 32 位随机值）后执行 `./opauth --selftest`（Windows 为 `.\opauth.exe --selftest`），预期退出码 0 且输出一行 `selftest ok: operator_auth=1 role_isolation=1 audit_replay=1 revoke=1 no_socket=1`。正常监听验证需在本地生成自签证书后用 `--tls-cert ./certs/server.crt --tls-key ./certs/server.key` 启动 HTTPS，未在写卡时执行。

## 代码单元

源码按职责分为 9 段；下方每段依次是说明、一个围栏代码块与紧邻的 `条件：`、`检测/噪声：` 两行。按顺序拼合所有代码块（删除每块内的 `第 n/9 段` 段标注注释行）即为完整的 `operator认证审计.go`（UTF-8 无 BOM），可直接执行上方 `构建：` 与 `校验：` 命令。

### 1. 配置结构、会话声明与审计事件模型

定义卡头配置合并用的 Config/fileConfig、带 rc 退出码的 CardError、会话声明 sessionClaims、认证身份 identity 以及审计记录结构。auditEvent 把 D02 必备字段与本卡扩展字段（操作者、会话、动作、结果）合并为同一 JSON 行结构。

```go
// operator认证审计.go 第 1/9 段：配置结构、会话声明与审计事件模型
// operator认证审计.go —— 仅用于已授权隔离靶场的操作端鉴权与审计教学实现。
// 边界：标准库单文件；令牌只从环境变量或未入库 JSON 配置读取；审计日志不记录令牌原文。
package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"
	"unicode/utf8"
)

const (
	componentName     = "server"
	tokenPrefix       = "ops1."
	defaultURI        = "/api/v1"
	defaultListenHost = "127.0.0.1"
	maxRequestBody    = 1048576
)

var (
	tokenRe = regexp.MustCompile(`^[A-Za-z0-9._~-]{16,256}$`)
	idRe    = regexp.MustCompile(`^[0-9a-f]{16}$`)
	nameRe  = regexp.MustCompile(`^[A-Za-z0-9._-]{1,64}$`)
)

// Config 保存四层合并后的运行参数；令牌字段只驻留内存，不写日志。
type Config struct {
	ListenHost    string
	Port          int
	URI           string
	AuthToken     string
	OperatorToken string
	OperatorName  string
	LogFile       string
	TLSCert       string
	TLSKey        string
	Selftest      bool
}

// fileConfig 对应未入库 JSON 配置；空字符串或 0 视为未设置。
type fileConfig struct {
	ListenHost    string `json:"listen_host"`
	Port          int    `json:"c2_port"`
	URI           string `json:"uri"`
	AuthToken     string `json:"auth_token"`
	OperatorToken string `json:"operator_token"`
	OperatorName  string `json:"operator_name"`
	LogFile       string `json:"log_file"`
	TLSCert       string `json:"tls_cert"`
	TLSKey        string `json:"tls_key"`
}

// CardError 统一承载 D02 退出码分类与错误短码；Detail 不含敏感值。
type CardError struct {
	Code   int
	Short  string
	Detail string
}

// Error 返回短错误码与说明的组合文本，便于本地错误聚合。
func (e *CardError) Error() string { return e.Short + ": " + e.Detail }

// sessionClaims 是 HMAC 签名会话令牌载荷；JTI 用于吊销与审计会话定位。
type sessionClaims struct {
	Sub string `json:"sub"`
	JTI string `json:"jti"`
	IAT int64  `json:"iat"`
	Exp int64  `json:"exp"`
}

// identity 表示通过鉴权的调用方；Signed=false 表示直接使用静态操作员令牌。
type identity struct {
	Subject string
	JTI     string
	Signed  bool
}

type ctxKey int

const (
	ctxIdentity ctxKey = iota
	ctxAuditMeta
)

// auditMeta 随单请求传递，由路由补充目标 sid/tid，避免鉴权中间件重复读请求体。
type auditMeta struct {
	requestID string
	start     time.Time
	sid       string
	tid       string
}

// auditEvent 对齐 D02 固定日志字段，并显式声明 D04 request_id 与操作审计扩展字段。
type auditEvent struct {
	TS              string `json:"ts"`
	Level           string `json:"level"`
	Component       string `json:"component"`
	Event           string `json:"event"`
	SessionID       string `json:"session_id"`
	TaskID          string `json:"task_id"`
	RC              int    `json:"rc"`
	Msg             string `json:"msg"`
	Operator        string `json:"operator"`
	OperatorSession string `json:"operator_session"`
	Action          string `json:"action"`
	Result          string `json:"result"`
	HTTPStatus      int    `json:"http_status"`
	RequestID       string `json:"request_id"`
	RemoteAddr      string `json:"remote_addr,omitempty"`
	DurationMS      int64  `json:"duration_ms"`
	Err             string `json:"err,omitempty"`
}
```
条件：见卡头「前提与权限」与上方配置表；本段为 `operator认证审计.go` 第 1/9 段，需按段序与相邻段拼合成单文件后使用，运行或离线自检仅用于已授权隔离靶场。
检测/噪声：本段在 `--selftest`（或无网络自检参数）下不打开监听套接字、不产生外部网络流量；正常 HTTPS 服务模式下的网络与主机观测见下方「对应检测观测」。

### 2. 审计过滤、错误信封与路由动作映射

提供审计回放过滤结构 auditFilter、统一错误信封 errorEnvelope、HTTP 状态与 rc 映射以及错误写出函数。writeErr 负责输出 401 时的 WWW-Authenticate 头，并保证 data 字段为单行不超过 256 字符的文本。

```go
// operator认证审计.go 第 2/9 段：审计过滤、错误信封与路由动作映射
// auditFilter 为回放查询条件；Session 同时匹配操作会话标识与目标 session_id。
type auditFilter struct {
	Operator string
	Session  string
	Action   string
	Result   string
	FromMS   int64
	ToMS     int64
	Limit    int
}

// newErr 构造受控错误，Code 严格取 D02 的 0-4 分类。
func newErr(code int, short, detail string) *CardError {
	return &CardError{Code: code, Short: short, Detail: detail}
}

// errorEnvelope 是 D03 第 6 节错误信封，所有 HTTP 错误响应共用。
type errorEnvelope struct {
	V     int    `json:"v"`
	Type  string `json:"type"`
	Sid   string `json:"sid"`
	Tid   string `json:"tid"`
	Seq   int    `json:"seq"`
	Total int    `json:"total"`
	Enc   string `json:"enc"`
	TS    int64  `json:"ts"`
	RC    int    `json:"rc"`
	Err   string `json:"err"`
	Data  string `json:"data"`
}

// sanitizeLine 去除换行与控制字符并按字节上限截断，截断处保持合法 UTF-8。
func sanitizeLine(s string, max int) string {
	s = strings.ReplaceAll(strings.ReplaceAll(s, "\r", " "), "\n", " ")
	if len(s) <= max {
		return s
	}
	b := []byte(s[:max])
	for len(b) > 0 && !utf8.Valid(b) {
		b = b[:len(b)-1]
	}
	return string(b)
}

// randomHex 用 CSPRNG 生成 n 字节随机数的小写十六进制字符串。
func randomHex(n int) (string, error) {
	buf := make([]byte, n)
	if _, err := rand.Read(buf); err != nil {
		return "", err
	}
	return hex.EncodeToString(buf), nil
}

// httpStatusFor 按 D02 第 5.2 节保持每个短码只对应一个 HTTP 状态码。
func httpStatusFor(short string) int {
	switch short {
	case "E_ARG", "E_VERIFY", "E_JSON", "E_VERSION", "E_TYPE":
		return http.StatusBadRequest
	case "E_AUTH", "E_PERM":
		return http.StatusUnauthorized
	case "E_NOT_FOUND":
		return http.StatusNotFound
	case "E_FRAG", "E_TIMEOUT":
		return http.StatusConflict
	case "E_FRAME":
		return http.StatusRequestEntityTooLarge
	case "E_RATE_LIMIT":
		return http.StatusTooManyRequests
	default:
		return http.StatusServiceUnavailable
	}
}

// statusRC 把最终 HTTP 状态映射回 D02 日志 rc 分类，供审计行填写结果码。
func statusRC(status int) int {
	switch {
	case status >= 200 && status < 400:
		return 0
	case status == http.StatusUnauthorized:
		return 4
	case status == http.StatusBadRequest || status == http.StatusNotFound:
		return 1
	case status == http.StatusConflict || status == http.StatusRequestEntityTooLarge:
		return 3
	default:
		return 2
	}
}

// writeJSON 输出 UTF-8 JSON；调用方保证不在 204 响应上调用。
func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

// writeErr 输出 D03 error 信封；401 按 RFC 6750 设置 WWW-Authenticate。
func writeErr(w http.ResponseWriter, sid, tid string, ce *CardError, invalidToken bool) {
	status := httpStatusFor(ce.Short)
	if status == http.StatusUnauthorized {
		challenge := `Bearer realm="cskf"`
		if invalidToken {
			challenge += `, error="invalid_token"`
		}
		w.Header().Set("WWW-Authenticate", challenge)
	}
	writeJSON(w, status, errorEnvelope{
		V: 1, Type: "error", Sid: sid, Tid: tid, Seq: 0, Total: 1, Enc: "utf8",
		TS: time.Now().UnixMilli(), RC: ce.Code, Err: ce.Short, Data: sanitizeLine(ce.Detail, 256),
	})
}

// routeAction 把方法与路径归类为稳定动作名，避免把任意原始路径写进审计字段。
func routeAction(method, path string, uri string) string {
	switch {
	case path == "/api/session" && method == http.MethodPost:
		return "session.issue"
	case path == "/api/session" && method == http.MethodDelete:
		return "session.revoke"
	case path == "/api/audit":
		return "audit.replay"
	case strings.HasSuffix(path, "/sessions"):
		return "sessions.list"
	case strings.Contains(path, "/tasks") && method == http.MethodPost:
		return "tasks.enqueue"
	case strings.Contains(path, "/tasks"):
		return "tasks.get"
	case strings.HasPrefix(path, uri+"/operator/") || strings.HasPrefix(path, "/api/"):
		return "operator.other"
	default:
		return "implant.endpoint"
	}
}

// digestToken 对令牌计算 SHA-256，恒定时间比较只针对 32 字节摘要进行。
func digestToken(token string) []byte {
	sum := sha256.Sum256([]byte(token))
	return sum[:]
}
```
条件：见卡头「前提与权限」与上方配置表；本段为 `operator认证审计.go` 第 2/9 段，需按段序与相邻段拼合成单文件后使用，运行或离线自检仅用于已授权隔离靶场。
检测/噪声：本段在 `--selftest`（或无网络自检参数）下不打开监听套接字、不产生外部网络流量；正常 HTTPS 服务模式下的网络与主机观测见下方「对应检测观测」。

### 3. 令牌签发、HMAC 验证、吊销与角色鉴权

由 OPERATOR_TOKEN 域分隔派生签名子密钥，签发带 jti 的 ops1. 前缀无状态会话令牌，并支持签名常量时间校验、到期检查与内存 jti 吊销表。authenticate 按 operator/implant 角色与 allowLegacy 开关分别校验静态令牌和签名会话。

```go
// operator认证审计.go 第 3/9 段：令牌签发、HMAC 验证、吊销与角色鉴权
// deriveSessionKey 用 HMAC-SHA256 从操作员令牌派生会话签名密钥并做域分离。
// 这样无需新增密钥占位符；轮换 <OPERATOR_TOKEN> 时旧签名会话同时失效。
func deriveSessionKey(operatorToken string) []byte {
	mac := hmac.New(sha256.New, []byte(operatorToken))
	_, _ = mac.Write([]byte("cskf-operator-session-key-v1"))
	return mac.Sum(nil)
}

// authn 保存签名密钥与已吊销 JTI 集合；过期吊销项按时间惰性清理。
type authn struct {
	cfg     Config
	mu      sync.Mutex
	revoked map[string]int64
}

// newAuthn 初始化鉴权组件；签名密钥派生自 <OPERATOR_TOKEN>。
func newAuthn(cfg Config) *authn {
	return &authn{cfg: cfg, revoked: make(map[string]int64)}
}

// issueSession 为已通过静态操作员令牌校验的主体签发 30 分钟会话令牌。
// 输出格式 ops1.<base64url(payload)>.<base64url(sig)>，字符集满足 Bearer 规则。
func (a *authn) issueSession(subject string, ttl time.Duration) (string, sessionClaims, *CardError) {
	jti, err := randomHex(8)
	if err != nil {
		return "", sessionClaims{}, newErr(2, "E_INTERNAL", "random source failed")
	}
	now := time.Now()
	claims := sessionClaims{
		Sub: subject, JTI: jti, IAT: now.Unix(), Exp: now.Add(ttl).Unix(),
	}
	body, err := json.Marshal(claims)
	if err != nil {
		return "", sessionClaims{}, newErr(2, "E_INTERNAL", "claims marshal failed")
	}
	part := base64.RawURLEncoding.EncodeToString(body)
	mac := hmac.New(sha256.New, deriveSessionKey(a.cfg.OperatorToken))
	_, _ = mac.Write([]byte(tokenPrefix + part))
	sig := base64.RawURLEncoding.EncodeToString(mac.Sum(nil))
	return tokenPrefix + part + "." + sig, claims, nil
}

// verifySession 先验 HMAC 签名再解析声明，检查有效期与吊销表，不记录令牌内容。
func (a *authn) verifySession(token string) (sessionClaims, *CardError) {
	rest, ok := strings.CutPrefix(token, tokenPrefix)
	if !ok {
		return sessionClaims{}, newErr(4, "E_AUTH", "not a signed session token")
	}
	parts := strings.Split(rest, ".")
	if len(parts) != 2 {
		return sessionClaims{}, newErr(4, "E_AUTH", "malformed session token")
	}
	body, err := base64.RawURLEncoding.DecodeString(parts[0])
	if err != nil {
		return sessionClaims{}, newErr(4, "E_AUTH", "invalid session payload encoding")
	}
	sig, err := base64.RawURLEncoding.DecodeString(parts[1])
	if err != nil {
		return sessionClaims{}, newErr(4, "E_AUTH", "invalid session signature encoding")
	}
	mac := hmac.New(sha256.New, deriveSessionKey(a.cfg.OperatorToken))
	_, _ = mac.Write([]byte(tokenPrefix + parts[0]))
	// hmac.Equal 内部为恒定时间比较，签名不符直接拒绝，不解析未验证内容。
	if !hmac.Equal(sig, mac.Sum(nil)) {
		return sessionClaims{}, newErr(4, "E_AUTH", "session signature mismatch")
	}
	var claims sessionClaims
	if err := json.Unmarshal(body, &claims); err != nil || !nameRe.MatchString(claims.Sub) {
		return sessionClaims{}, newErr(4, "E_AUTH", "session claims invalid")
	}
	now := time.Now().Unix()
	if claims.Exp <= now || claims.IAT > now+60 || claims.Exp-claims.IAT > 3600 {
		return sessionClaims{}, newErr(4, "E_AUTH", "session token expired or invalid window")
	}
	a.mu.Lock()
	// 惰性清理已过期吊销记录，避免长期运行时吊销表无限增长。
	for k, exp := range a.revoked {
		if exp <= now {
			delete(a.revoked, k)
		}
	}
	_, isRevoked := a.revoked[claims.JTI]
	a.mu.Unlock()
	if isRevoked {
		return sessionClaims{}, newErr(4, "E_AUTH", "session token revoked")
	}
	return claims, nil
}

// revoke 把当前签名会话的 JTI 加入吊销表；静态令牌不支持单会话吊销。
func (a *authn) revoke(claims sessionClaims) {
	a.mu.Lock()
	a.revoked[claims.JTI] = claims.Exp
	a.mu.Unlock()
}

// extractBearer 只接受唯一 Authorization 头与合法 Bearer 语法；忽略 access_token 查询参数。
func extractBearer(r *http.Request) (string, *CardError) {
	vals := r.Header.Values("Authorization")
	if len(vals) != 1 {
		return "", newErr(4, "E_AUTH", "authorization header missing or duplicated")
	}
	fields := strings.Fields(vals[0])
	if len(fields) != 2 || !strings.EqualFold(fields[0], "Bearer") || !tokenRe.MatchString(fields[1]) {
		return "", newErr(4, "E_AUTH", "bearer token syntax invalid")
	}
	return fields[1], nil
}

// authenticate 按角色校验凭据：operator 接受签名会话或操作员令牌；implant 只接受 <AUTH_TOKEN>。
func (a *authn) authenticate(r *http.Request, role string, allowLegacy bool) (identity, *CardError) {
	tok, ce := extractBearer(r)
	if ce != nil {
		return identity{}, ce
	}
	// 角色为 operator 时先尝试签名会话，再回退静态令牌，避免普通字符串相等比较。
	if role == "operator" && strings.HasPrefix(tok, tokenPrefix) {
		claims, sce := a.verifySession(tok)
		if sce != nil {
			return identity{}, sce
		}
		return identity{Subject: claims.Sub, JTI: claims.JTI, Signed: true}, nil
	}
	want := a.cfg.OperatorToken
	if role == "implant" {
		want = a.cfg.AuthToken
	}
	// D04 <URI>/operator/* 在 v1 兼容模式下也接受 <AUTH_TOKEN>；/api/* 不兼容降级。
	if subtleDigestEqual(digestToken(tok), digestToken(want)) {
		return identity{Subject: a.cfg.OperatorName, JTI: "static"}, nil
	}
	if role == "operator" && allowLegacy && subtleDigestEqual(digestToken(tok), digestToken(a.cfg.AuthToken)) {
		return identity{Subject: a.cfg.OperatorName, JTI: "static"}, nil
	}
	return identity{}, newErr(4, "E_AUTH", "token rejected")
}
```
条件：见卡头「前提与权限」与上方配置表；本段为 `operator认证审计.go` 第 3/9 段，需按段序与相邻段拼合成单文件后使用，运行或离线自检仅用于已授权隔离靶场。
检测/噪声：本段在 `--selftest`（或无网络自检参数）下不打开监听套接字、不产生外部网络流量；正常 HTTPS 服务模式下的网络与主机观测见下方「对应检测观测」。

### 4. 恒定时间比较与 JSONL 审计落盘回放

封装摘要恒定时间比较，并实现互斥锁保护的 JSONL 审计文件追加与按过滤条件逐行解析回放。auditEvent.matches 支持操作者、会话（同时匹配 jti 与植入端 sid）、动作、结果和时间区间组合过滤，limit 截断返回。

```go
// operator认证审计.go 第 4/9 段：恒定时间比较与 JSONL 审计落盘回放
// subtleDigestEqual 包装 hmac.Equal 做等长摘要恒定时间比较。
func subtleDigestEqual(a, b []byte) bool {
	return hmac.Equal(a, b)
}

// auditStore 用互斥锁串行化追加写；每次打开即关闭，便于 Windows 测试后删除文件。
type auditStore struct {
	mu   sync.Mutex
	path string
}

// newAuditStore 校验日志目录可创建并确保文件以 0600 权限建立，不预写任何内容。
func newAuditStore(path string) (*auditStore, *CardError) {
	if path == "" || len(path) > 260 || strings.Contains(path, "..") {
		return nil, newErr(1, "E_ARG", "invalid audit log path")
	}
	dir := filepath.Dir(path)
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return nil, newErr(4, "E_PERM", "audit directory create failed")
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
	if err != nil {
		return nil, newErr(4, "E_PERM", "audit log open failed")
	}
	_ = f.Close()
	return &auditStore{path: path}, nil
}

// append 在锁内写一整行 JSON；写入失败返回 E_PERM/E_INTERNAL 供调用方决定是否降级。
func (s *auditStore) append(ev auditEvent) *CardError {
	s.mu.Lock()
	defer s.mu.Unlock()
	// 固定字段补齐，扩展字段已在结构体标签中显式列出。
	ev.TS = time.Now().UTC().Format("2006-01-02T15:04:05.000Z")
	ev.Level = "INFO"
	if ev.RC != 0 {
		ev.Level = "WARN"
	}
	if ev.RC >= 4 || ev.RC == 2 {
		ev.Level = "ERROR"
	}
	if ev.RC == 4 && ev.Result == "denied" {
		ev.Level = "WARN"
	}
	ev.Component = componentName
	ev.Event = "operator.audit"
	ev.Msg = sanitizeLine(ev.Msg, 256)
	line, err := json.Marshal(ev)
	if err != nil {
		return newErr(2, "E_INTERNAL", "audit marshal failed")
	}
	f, err := os.OpenFile(s.path, os.O_APPEND|os.O_WRONLY, 0o600)
	if err != nil {
		return newErr(4, "E_PERM", "audit log open failed")
	}
	_, werr := f.Write(append(line, '\n'))
	cerr := f.Close()
	if werr != nil || cerr != nil {
		return newErr(2, "E_INTERNAL", "audit write failed")
	}
	return nil
}

// matches 判断一条审计记录是否满足过滤条件；FromMS/ToMS 闭区间比较，0 表示不限。
func (e auditEvent) matches(f auditFilter) bool {
	if f.Operator != "" && e.Operator != f.Operator {
		return false
	}
	if f.Session != "" && e.OperatorSession != f.Session && e.SessionID != f.Session {
		return false
	}
	if f.Action != "" && e.Action != f.Action || f.Result != "" && e.Result != f.Result {
		return false
	}
	// 审计回放按写入时间过滤；同一时间戳的多条记录保持文件原始顺序。
	ts, err := time.Parse("2006-01-02T15:04:05.000Z", e.TS)
	if err != nil {
		return false
	}
	ms := ts.UnixMilli()
	return (f.FromMS == 0 || ms >= f.FromMS) && (f.ToMS == 0 || ms <= f.ToMS)
}

// query 顺序扫描 JSONL 并返回按时间正序的最多 Limit 条匹配记录，损坏行报错不静默跳过。
func (s *auditStore) query(f auditFilter) ([]auditEvent, *CardError) {
	if f.Limit <= 0 || f.Limit > 1000 {
		return nil, newErr(1, "E_ARG", "audit limit must be 1-1000")
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	fh, err := os.Open(s.path)
	if err != nil {
		return nil, newErr(4, "E_PERM", "audit log read failed")
	}
	defer fh.Close()
	out := make([]auditEvent, 0)
	sc := bufio.NewScanner(fh)
	sc.Buffer(make([]byte, 4096), 65536)
	for sc.Scan() {
		// 跳过空行后严格解析；单条日志损坏立即返回 E_VERIFY，防审计漏检被掩盖。
		line := bytes.TrimSpace(sc.Bytes())
		if len(line) == 0 {
			continue
		}
		var ev auditEvent
		if err := json.Unmarshal(line, &ev); err != nil {
			return nil, newErr(3, "E_VERIFY", "audit log contains corrupt line")
		}
		if ev.matches(f) {
			out = append(out, ev)
			if len(out) >= f.Limit {
				break
			}
		}
	}
	if err := sc.Err(); err != nil {
		return nil, newErr(2, "E_INTERNAL", "audit scan failed")
	}
	return out, nil
}

// statusRecorder 捕获路由写出的状态码，使审计事件与真实 HTTP 结果一致。
type statusRecorder struct {
	http.ResponseWriter
	status int
}

// WriteHeader 记录最终状态码后委托给底层 ResponseWriter。
func (w *statusRecorder) WriteHeader(status int) {
	if w.status == 0 {
		w.status = status
	}
	w.ResponseWriter.WriteHeader(status)
}
```
条件：见卡头「前提与权限」与上方配置表；本段为 `operator认证审计.go` 第 4/9 段，需按段序与相邻段拼合成单文件后使用，运行或离线自检仅用于已授权隔离靶场。
检测/噪声：本段在 `--selftest`（或无网络自检参数）下不打开监听套接字、不产生外部网络流量；正常 HTTPS 服务模式下的网络与主机观测见下方「对应检测观测」。

### 5. 鉴权中间件入口与审计记录组装

实现中间件总入口 ServeHTTP：放行健康检查、判定路由角色、忽略 access_token 查询令牌、执行认证并把结果写入上下文。请求完成后统一组装 auditEvent（含 request_id、耗时、结果分类与 WARN 提示）并追加落盘。

```go
// operator认证审计.go 第 5/9 段：鉴权中间件入口与审计记录组装
// Write 未显式调用 WriteHeader 时默认记录 200。
func (w *statusRecorder) Write(b []byte) (int, error) {
	if w.status == 0 {
		w.status = http.StatusOK
	}
	return w.ResponseWriter.Write(b)
}

// middleware 持有鉴权与审计依赖；healthz 之外的路径均先过鉴权再进路由。
type middleware struct {
	cfg   Config
	auth  *authn
	audit *auditStore
}

// ServeHTTP 实现统一鉴权与审计包装：/api/* 与 <URI>/operator/* 走操作员角色，
// <URI>/register、/poll、/result 走植入体角色；查询串 access_token 忽略并记 WARN。
func (m *middleware) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	p := r.URL.Path
	if p == "/healthz" || p == m.cfg.URI+"/healthz" {
		if r.Method != http.MethodGet {
			writeErr(w, "", "", newErr(1, "E_NOT_FOUND", "method or path not found"), false)
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"status": "ok", "version": "1.0"})
		return
	}
	role := "implant"
	if p == "/api" || strings.HasPrefix(p, "/api/") || strings.HasPrefix(p, m.cfg.URI+"/operator/") {
		role = "operator"
	} else if p != m.cfg.URI+"/register" && p != m.cfg.URI+"/poll" && p != m.cfg.URI+"/result" {
		writeErr(w, "", "", newErr(1, "E_NOT_FOUND", "endpoint not found"), false)
		return
	}
	// 按 D04 第 1.4 节忽略 URL 中的 access_token，且不打印其值。
	_, hasQueryToken := r.URL.Query()["access_token"]
	rid, err := randomHex(8)
	if err != nil {
		writeErr(w, "", "", newErr(2, "E_INTERNAL", "random source failed"), false)
		return
	}
	meta := &auditMeta{requestID: rid, start: time.Now()}
	// 预先写入上下文，使鉴权失败与成功路径共用同一份 request_id 和起点。
	ctx := context.WithValue(r.Context(), ctxAuditMeta, meta)
	r = r.WithContext(ctx)
	allowLegacy := strings.HasPrefix(p, m.cfg.URI+"/operator/")
	id, ce := m.auth.authenticate(r, role, allowLegacy)
	if ce != nil {
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		rec := &statusRecorder{ResponseWriter: w}
		invalid := r.Header.Get("Authorization") != "" && ce.Detail != "authorization header missing or duplicated"
		writeErr(rec, "", "", ce, invalid)
		m.writeAudit(r, rec.status, id, routeAction(r.Method, r.URL.Path, m.cfg.URI), "denied", meta, hasQueryToken, ce)
		return
	}
	rec := &statusRecorder{ResponseWriter: w}
	r = r.WithContext(context.WithValue(r.Context(), ctxIdentity, id))
	m.route(rec, r, role)
	result := "ok"
	if rec.status == http.StatusUnauthorized {
		result = "denied"
	} else if rec.status >= 400 {
		result = "error"
	}
	m.writeAudit(r, rec.status, id, routeAction(r.Method, r.URL.Path, m.cfg.URI), result, meta, hasQueryToken, nil)
}

// writeAudit 组装审计记录并落盘；审计写失败时只返回服务自身错误，不泄露令牌。
func (m *middleware) writeAudit(r *http.Request, status int, id identity, action, result string, meta *auditMeta, queryToken bool, authCE *CardError) {
	sid := meta.sid
	if !idRe.MatchString(sid) {
		sid = ""
	}
	tid := meta.tid
	if !idRe.MatchString(tid) {
		tid = ""
	}
	msg := "operator request completed"
	if result == "denied" {
		msg = "operator request denied"
	} else if result == "error" {
		msg = "operator request rejected or failed"
	}
	errText := ""
	if authCE != nil {
		errText = authCE.Short + ": " + authCE.Detail
	} else if result != "ok" {
		errText = "HTTP_STATUS_" + strconv.Itoa(status)
	}
	if queryToken {
		errText = strings.TrimSpace(errText + " WARN access_token query parameter ignored")
	}
	rc := statusRC(status)
	if authCE != nil {
		rc = authCE.Code
	}
	jti := id.JTI
	if jti == "" {
		jti = "unauthenticated"
	}
	ev := auditEvent{
		SessionID: sid, TaskID: tid, RC: rc, Msg: msg,
		Operator: id.Subject, OperatorSession: jti, Action: action, Result: result,
		HTTPStatus: status, RequestID: meta.requestID, RemoteAddr: r.RemoteAddr,
		DurationMS: time.Since(meta.start).Milliseconds(), Err: sanitizeLine(errText, 256),
	}
	if rc >= 4 && result != "denied" {
		ev.RC = 4
	}
	_ = m.audit.append(ev)
}
```
条件：见卡头「前提与权限」与上方配置表；本段为 `operator认证审计.go` 第 5/9 段，需按段序与相邻段拼合成单文件后使用，运行或离线自检仅用于已授权隔离靶场。
检测/噪声：本段在 `--selftest`（或无网络自检参数）下不打开监听套接字、不产生外部网络流量；正常 HTTPS 服务模式下的网络与主机观测见下方「对应检测观测」。

### 6. 操作端路由、会话签发吊销与审计查询

在鉴权通过后分发 /api/session（签发与吊销）和 /api/audit（过滤查询），并给出会话列表与任务入队的最小演示响应。签发会话强制要求静态操作员令牌，吊销操作只允许作用于签名会话令牌。

```go
// operator认证审计.go 第 6/9 段：操作端路由、会话签发吊销与审计查询
// route 是鉴权通过后的最小路由：演示 /api/* 与 D04 /operator/* 的共用鉴权及审计查询。
func (m *middleware) route(w http.ResponseWriter, r *http.Request, role string) {
	p := r.URL.Path
	id := identity{}
	if v, ok := r.Context().Value(ctxIdentity).(identity); ok {
		id = v
	}
	if p == "/api/session" {
		m.handleSession(w, r, id)
		return
	}
	if p == "/api/audit" {
		if r.Method != http.MethodGet {
			writeErr(w, "", "", newErr(1, "E_NOT_FOUND", "method or path not found"), false)
			return
		}
		m.handleAuditQuery(w, r)
		return
	}
	if role == "implant" {
		m.handleImplantDemo(w, r)
		return
	}
	// /api/sessions、/api/tasks 等 145 风格路径与 D04 /operator/* 路径在此处并列演示鉴权。
	switch {
	case r.Method == http.MethodGet && (p == "/api/sessions" || p == m.cfg.URI+"/operator/sessions"):
		writeJSON(w, http.StatusOK, map[string]any{"v": 1, "server_ts": time.Now().UnixMilli(), "sessions": []any{}, "operator": id.Subject})
	case r.Method == http.MethodPost && (p == "/api/tasks" || p == m.cfg.URI+"/operator/tasks"):
		var body struct {
			Sid       string `json:"sid"`
			SessionID string `json:"session_id"`
			Command   string `json:"command"`
		}
		if ce := decodeBody(r, &body); ce != nil {
			writeErr(w, "", "", ce, false)
			return
		}
		sid := body.Sid
		if sid == "" {
			sid = body.SessionID
		}
		if v, ok := r.Context().Value(ctxAuditMeta).(*auditMeta); ok {
			v.sid = sid
		}
		// 本卡不执行任务队列语义；入队演示只校验会话 ID 形状与命令字段非空。
		if !idRe.MatchString(sid) || body.Command == "" {
			writeErr(w, sid, "", newErr(1, "E_ARG", "valid sid and non-empty command required"), false)
			return
		}
		tid, err := randomHex(8)
		if err != nil {
			writeErr(w, sid, "", newErr(2, "E_INTERNAL", "random source failed"), false)
			return
		}
		if v, ok := r.Context().Value(ctxAuditMeta).(*auditMeta); ok {
			v.tid = tid
		}
		w.Header().Set("Location", m.cfg.URI+"/operator/tasks/"+tid)
		writeJSON(w, http.StatusCreated, map[string]any{"tid": tid, "state": "pending"})
	case r.Method == http.MethodGet && strings.HasPrefix(p, "/api/tasks/"):
		tid := strings.TrimPrefix(p, "/api/tasks/")
		if v, ok := r.Context().Value(ctxAuditMeta).(*auditMeta); ok {
			v.tid = tid
		}
		if !idRe.MatchString(tid) {
			writeErr(w, "", tid, newErr(1, "E_NOT_FOUND", "task id invalid"), false)
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"task_id": tid, "operator": id.Subject})
	default:
		writeErr(w, "", "", newErr(1, "E_NOT_FOUND", "endpoint not found"), false)
	}
}

// handleSession 用已认证主体签发新会话，或对当前签名会话执行吊销。
func (m *middleware) handleSession(w http.ResponseWriter, r *http.Request, id identity) {
	switch r.Method {
	case http.MethodPost:
		// 仅允许静态操作员令牌换取会话令牌，避免被盗会话无限自我续期。
		if id.Signed {
			writeErr(w, "", "", newErr(4, "E_PERM", "static operator token required for session issuance"), false)
			return
		}
		tok, claims, ce := m.auth.issueSession(id.Subject, 30*time.Minute)
		if ce != nil {
			writeErr(w, "", "", ce, false)
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"token": tok, "expires_at": claims.Exp, "operator": claims.Sub})
	case http.MethodDelete:
		if !id.Signed {
			writeErr(w, "", "", newErr(1, "E_ARG", "only signed session tokens can be revoked"), false)
			return
		}
		m.auth.revoke(sessionClaims{JTI: id.JTI, Exp: time.Now().Add(30 * time.Minute).Unix()})
		writeJSON(w, http.StatusOK, map[string]any{"revoked": true})
	default:
		writeErr(w, "", "", newErr(1, "E_NOT_FOUND", "method not found"), false)
	}
}

// handleAuditQuery 解析回放过滤条件并返回审计记录数组；limit 默认 200、上限 1000。
func (m *middleware) handleAuditQuery(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	limit := 200
	if raw := q.Get("limit"); raw != "" {
		n, err := strconv.Atoi(raw)
		if err != nil || n < 1 || n > 1000 {
			writeErr(w, "", "", newErr(1, "E_ARG", "limit must be integer 1-1000"), false)
			return
		}
		limit = n
	}
	f := auditFilter{
		Operator: q.Get("operator"), Session: q.Get("session"),
		Action: q.Get("action"), Result: q.Get("result"), Limit: limit,
	}
	if f.Result != "" && f.Result != "ok" && f.Result != "denied" && f.Result != "error" {
		writeErr(w, "", "", newErr(1, "E_ARG", "result must be ok, denied or error"), false)
		return
	}
	var ok bool
	f.FromMS, ok = parseOptionalInt(q.Get("from_ms"))
	if !ok {
		writeErr(w, "", "", newErr(1, "E_ARG", "from_ms must be integer"), false)
		return
	}
	f.ToMS, ok = parseOptionalInt(q.Get("to_ms"))
	if !ok || f.FromMS < 0 || f.ToMS < 0 || f.FromMS > 0 && f.ToMS > 0 && f.FromMS > f.ToMS {
		writeErr(w, "", "", newErr(1, "E_ARG", "invalid time range"), false)
		return
	}
	events, ce := m.audit.query(f)
	if ce != nil {
		writeErr(w, "", "", ce, false)
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"v": 1, "count": len(events), "events": events})
}
```
条件：见卡头「前提与权限」与上方配置表；本段为 `operator认证审计.go` 第 6/9 段，需按段序与相邻段拼合成单文件后使用，运行或离线自检仅用于已授权隔离靶场。
检测/噪声：本段在 `--selftest`（或无网络自检参数）下不打开监听套接字、不产生外部网络流量；正常 HTTPS 服务模式下的网络与主机观测见下方「对应检测观测」。

### 7. 参数解析辅助、演示路由、请求体校验与配置读取

实现可选整数参数解析、植入端三端点的令牌隔离演示桩、严格 JSON 对象请求体读取以及命令行与配置文件定位解析。配置读取拒绝非 UTF-8 或 BOM 内容并做基本字段类型解析。

```go
// operator认证审计.go 第 7/9 段：参数解析辅助、演示路由、请求体校验与配置读取
// parseOptionalInt 解析可选整数参数，空串或非法格式返回 ok=false。
func parseOptionalInt(s string) (int64, bool) {
	if s == "" {
		return 0, true
	}
	n, err := strconv.ParseInt(s, 10, 64)
	return n, err == nil
}

// handleImplantDemo 仅提供鉴权通过后的最小植入体响应，用于验证令牌角色隔离。
func (m *middleware) handleImplantDemo(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeErr(w, "", "", newErr(1, "E_NOT_FOUND", "method not found"), false)
		return
	}
	switch r.URL.Path {
	case m.cfg.URI + "/register":
		var req struct {
			V         int    `json:"v"`
			ImplantID string `json:"implant_id"`
		}
		if ce := decodeBody(r, &req); ce != nil {
			writeErr(w, "", "", ce, false)
			return
		}
		if req.V != 1 || !nameRe.MatchString(req.ImplantID) {
			writeErr(w, "", "", newErr(1, "E_ARG", "invalid register fields"), false)
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"v": 1, "sid": "a1b2c3d4e5f60718", "interval": 60, "jitter": 20, "max_frame": 1048576, "server_ts": time.Now().UnixMilli(), "lease_seconds": 60})
	default:
		writeErr(w, "", "", newErr(1, "E_NOT_FOUND", "demo endpoint only implements register"), false)
	}
}

// decodeBody 按 maxRequestBody 限长并拒绝 BOM、非 UTF-8 与畸形 JSON 对象。
func decodeBody(r *http.Request, dst any) *CardError {
	media := strings.ToLower(strings.TrimSpace(strings.SplitN(r.Header.Get("Content-Type"), ";", 2)[0]))
	if media != "application/json" {
		return newErr(3, "E_TYPE", "Content-Type must be application/json")
	}
	if r.ContentLength > maxRequestBody {
		return newErr(3, "E_FRAME", "request body exceeds max_frame")
	}
	raw, err := io.ReadAll(io.LimitReader(r.Body, maxRequestBody+1))
	if err != nil {
		return newErr(3, "E_JSON", "request body read failed")
	}
	if len(raw) > maxRequestBody {
		return newErr(3, "E_FRAME", "request body exceeds max_frame")
	}
	trim := bytes.TrimLeft(raw, " \t\r\n")
	if len(raw) == 0 || !utf8.Valid(raw) || bytes.HasPrefix(raw, []byte{0xEF, 0xBB, 0xBF}) || len(trim) == 0 || trim[0] != '{' {
		return newErr(3, "E_JSON", "body must be non-empty UTF-8 JSON object without BOM")
	}
	dec := json.NewDecoder(bytes.NewReader(raw))
	if err := dec.Decode(dst); err != nil {
		return newErr(3, "E_JSON", "invalid JSON syntax or field type")
	}
	var extra any
	if err := dec.Decode(&extra); !errors.Is(err, io.EOF) {
		return newErr(3, "E_JSON", "trailing JSON content")
	}
	return nil
}

// parseCLI 解析命令行；令牌不提供命令行参数，避免出现在进程列表中。
func parseCLI(args []string) (Config, bool, *CardError) {
	fs := flag.NewFlagSet("operator-auth-audit", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	var cfg Config
	var configPath string
	var help bool
	fs.StringVar(&configPath, "config", "", "JSON config path")
	fs.StringVar(&cfg.ListenHost, "listen-host", "", "listen IP")
	fs.IntVar(&cfg.Port, "port", 0, "HTTPS port")
	fs.StringVar(&cfg.URI, "uri", "", "API prefix")
	fs.StringVar(&cfg.OperatorName, "operator-name", "", "default operator name")
	fs.StringVar(&cfg.LogFile, "audit-file", "", "audit JSONL path")
	fs.StringVar(&cfg.TLSCert, "tls-cert", "", "server certificate")
	fs.StringVar(&cfg.TLSKey, "tls-key", "", "server key")
	fs.BoolVar(&cfg.Selftest, "selftest", false, "offline selftest without sockets")
	fs.BoolVar(&help, "help", false, "show usage")
	if err := fs.Parse(args); err != nil || fs.NArg() > 0 {
		return cfg, false, newErr(1, "E_ARG", "invalid command line")
	}
	if help {
		return cfg, true, nil
	}
	cfgPath, explicit := resolveConfigPath(configPath, configPath != "")
	fc, ce := readFileConfig(cfgPath, explicit)
	if ce != nil {
		return cfg, false, ce
	}
	applyFileConfig(&cfg, fc)
	applyEnvConfig(&cfg)
	// 显式命令行参数最后覆盖环境变量层。
	fs.Visit(func(f *flag.Flag) { applyCLIFlag(&cfg, f.Name, fs) })
	ce = validateConfig(&cfg)
	return cfg, false, ce
}

// resolveConfigPath 决定配置文件路径来源，优先级为显式命令行高于环境变量高于默认值。
func resolveConfigPath(cliPath string, cliSet bool) (string, bool) {
	if cliSet && cliPath != "" {
		return cliPath, true
	}
	if v := os.Getenv("CSKF_CONFIG"); v != "" {
		return v, true
	}
	return "./cskf.json", false
}

// readFileConfig 读取 JSON 配置文件并拒绝 BOM 与非对象结构。
func readFileConfig(path string, explicit bool) (fileConfig, *CardError) {
	var fc fileConfig
	raw, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) && !explicit {
			return fc, nil
		}
		if errors.Is(err, os.ErrNotExist) {
			return fc, newErr(1, "E_ARG", "explicit config file not found")
		}
		return fc, newErr(4, "E_PERM", "config file read failed")
	}
	if len(raw) > 1048576 || !utf8.Valid(raw) || bytes.HasPrefix(raw, []byte{0xEF, 0xBB, 0xBF}) {
		return fc, newErr(3, "E_JSON", "invalid config encoding or size")
	}
	if err := json.Unmarshal(raw, &fc); err != nil {
		return fc, newErr(3, "E_VERIFY", "config JSON or field type invalid")
	}
	return fc, nil
}
```
条件：见卡头「前提与权限」与上方配置表；本段为 `operator认证审计.go` 第 7/9 段，需按段序与相邻段拼合成单文件后使用，运行或离线自检仅用于已授权隔离靶场。
检测/噪声：本段在 `--selftest`（或无网络自检参数）下不打开监听套接字、不产生外部网络流量；正常 HTTPS 服务模式下的网络与主机观测见下方「对应检测观测」。

### 8. 四层配置合并、参数校验与中间件装配

按文件、环境变量、显式命令行参数顺序覆盖配置字段，校验监听地址为回环/私网、令牌格式、URI 前缀与 TLS 文件存在性。newMiddleware 在启动前确保审计目录存在并构造认证与审计存储。

```go
// operator认证审计.go 第 8/9 段：四层配置合并、参数校验与中间件装配
// applyFileConfig 把非空/非零 JSON 字段写入配置，令牌空串不覆盖默认值。
func applyFileConfig(c *Config, f fileConfig) {
	if f.ListenHost != "" {
		c.ListenHost = f.ListenHost
	}
	if f.Port != 0 {
		c.Port = f.Port
	}
	if f.URI != "" {
		c.URI = f.URI
	}
	if f.AuthToken != "" {
		c.AuthToken = f.AuthToken
	}
	if f.OperatorToken != "" {
		c.OperatorToken = f.OperatorToken
	}
	if f.OperatorName != "" {
		c.OperatorName = f.OperatorName
	}
	if f.LogFile != "" {
		c.LogFile = f.LogFile
	}
	if f.TLSCert != "" {
		c.TLSCert = f.TLSCert
	}
	if f.TLSKey != "" {
		c.TLSKey = f.TLSKey
	}
}

// applyEnvConfig 读取 CSKF_* 环境变量；数字解析失败在 validateConfig 前由 envPort 返回错误。
func applyEnvConfig(c *Config) {
	if v := os.Getenv("CSKF_LISTEN_HOST"); v != "" {
		c.ListenHost = v
	}
	if v := os.Getenv("CSKF_C2_PORT"); v != "" {
		if n, err := strconv.Atoi(v); err == nil {
			c.Port = n
		} else {
			c.Port = -1
		}
	}
	if v := os.Getenv("CSKF_URI"); v != "" {
		c.URI = v
	}
	if v := os.Getenv("CSKF_AUTH_TOKEN"); v != "" {
		c.AuthToken = v
	}
	if v := os.Getenv("CSKF_OPERATOR_TOKEN"); v != "" {
		c.OperatorToken = v
	}
	if v := os.Getenv("CSKF_OPERATOR_NAME"); v != "" {
		c.OperatorName = v
	}
	if v := os.Getenv("CSKF_LOG_FILE"); v != "" {
		c.LogFile = v
	}
	if v := os.Getenv("CSKF_TLS_CERT"); v != "" {
		c.TLSCert = v
	}
	if v := os.Getenv("CSKF_TLS_KEY"); v != "" {
		c.TLSKey = v
	}
}

// applyCLIFlag 只覆盖用户在命令行显式传入的参数，保留配置与环境的默认值。
func applyCLIFlag(c *Config, name string, fs *flag.FlagSet) {
	switch name {
	case "listen-host":
		c.ListenHost = fs.Lookup(name).Value.String()
	case "port":
		if n, err := strconv.Atoi(fs.Lookup(name).Value.String()); err == nil {
			c.Port = n
		}
	case "uri":
		c.URI = fs.Lookup(name).Value.String()
	case "operator-name":
		c.OperatorName = fs.Lookup(name).Value.String()
	case "audit-file":
		c.LogFile = fs.Lookup(name).Value.String()
	case "tls-cert":
		c.TLSCert = fs.Lookup(name).Value.String()
	case "tls-key":
		c.TLSKey = fs.Lookup(name).Value.String()
	}
}

// validateConfig 校验监听地址、URI、令牌格式与 TLS 参数合法性。
func validateConfig(c *Config) *CardError {
	// 未显式设置字段补齐隔离靶场默认值；显式 0 端口已由解析层报错或在此拦截。
	if c.ListenHost == "" {
		c.ListenHost = defaultListenHost
	}
	if c.Port == 0 {
		c.Port = 8443
	}
	if c.URI == "" {
		c.URI = defaultURI
	}
	if c.OperatorName == "" {
		c.OperatorName = "lab-operator"
	}
	if c.LogFile == "" {
		c.LogFile = "./operator-audit.jsonl"
	}
	if c.TLSCert == "" {
		c.TLSCert = "./certs/server.crt"
	}
	if c.TLSKey == "" {
		c.TLSKey = "./certs/server.key"
	}
	ip := net.ParseIP(c.ListenHost)
	if ip == nil || (!ip.IsLoopback() && !ip.IsPrivate()) {
		return newErr(1, "E_ARG", "listen_host must be loopback or private IP")
	}
	if c.Port < 1 || c.Port > 65535 || !strings.HasPrefix(c.URI, "/") || strings.Contains(c.URI, "//") {
		return newErr(1, "E_ARG", "port or URI invalid")
	}
	if !tokenRe.MatchString(c.AuthToken) || !tokenRe.MatchString(c.OperatorToken) {
		return newErr(1, "E_ARG", "auth_token and operator_token must be 16-256 safe chars")
	}
	if !nameRe.MatchString(c.OperatorName) || strings.HasSuffix(c.URI, "/") {
		return newErr(1, "E_ARG", "operator_name or URI invalid")
	}
	return nil
}

// newMiddleware 装配中间件与演示路由；审计文件在构造阶段即校验可打开。
func newMiddleware(cfg Config) (*middleware, *CardError) {
	audit, ce := newAuditStore(cfg.LogFile)
	if ce != nil {
		return nil, ce
	}
	return &middleware{cfg: cfg, auth: newAuthn(cfg), audit: audit}, nil
}
```
条件：见卡头「前提与权限」与上方配置表；本段为 `operator认证审计.go` 第 8/9 段，需按段序与相邻段拼合成单文件后使用，运行或离线自检仅用于已授权隔离靶场。
检测/噪声：本段在 `--selftest`（或无网络自检参数）下不打开监听套接字、不产生外部网络流量；正常 HTTPS 服务模式下的网络与主机观测见下方「对应检测观测」。

### 9. 无网络离线自检与 HTTPS 服务入口

使用 httptest.ResponseRecorder 和临时审计目录逐项断言角色隔离、会话签发/吊销与审计回放过滤，全程不打开监听端口。正常模式以 ListenAndServeTLS 启动 HTTPS 并设置 40 秒写超时。

```go
// operator认证审计.go 第 9/9 段：无网络离线自检与 HTTPS 服务入口
// runSelftest 用 httptest.ResponseRecorder 直接调用处理器，全程不打开任何监听端口。
// 验证 401 挑战、角色隔离、签名会话签发、审计字段与回放查询、JTI 吊销。
func runSelftest(cfg Config) *CardError {
	tmp, err := os.MkdirTemp("", "cskf-opauth-")
	if err != nil {
		return newErr(2, "E_INTERNAL", "temp dir create failed")
	}
	defer os.RemoveAll(tmp)
	cfg.LogFile = filepath.Join(tmp, "audit.jsonl")
	m, ce := newMiddleware(cfg)
	if ce != nil {
		return ce
	}
	do := func(method, target, token string, body []byte) (*httptest.ResponseRecorder, map[string]any) {
		req := httptest.NewRequest(method, target, bytes.NewReader(body))
		if body != nil {
			req.Header.Set("Content-Type", "application/json; charset=utf-8")
		}
		if token != "" {
			req.Header.Set("Authorization", "Bearer "+token)
		}
		rec := httptest.NewRecorder()
		m.ServeHTTP(rec, req)
		var obj map[string]any
		_ = json.Unmarshal(rec.Body.Bytes(), &obj)
		return rec, obj
	}
	// 1) 无令牌与错误令牌访问 /api/* 均返回 401 E_AUTH 与 WWW-Authenticate。
	r0, j0 := do(http.MethodGet, "/api/sessions", "", nil)
	if r0.Code != 401 || r0.Header().Get("WWW-Authenticate") == "" || j0["err"] != "E_AUTH" {
		return newErr(3, "E_VERIFY", "missing-token assertion failed")
	}
	rBad, _ := do(http.MethodGet, "/api/sessions", "bad-token-00000000", nil)
	if rBad.Code != 401 || !strings.Contains(rBad.Header().Get("WWW-Authenticate"), "invalid_token") {
		return newErr(3, "E_VERIFY", "invalid-token challenge assertion failed")
	}
	// 2) 植入体令牌不能替代操作员令牌，静态操作员令牌可换取签名会话令牌。
	rImpl, _ := do(http.MethodGet, "/api/sessions", cfg.AuthToken, nil)
	if rImpl.Code != 401 {
		return newErr(3, "E_VERIFY", "implant token accepted on operator endpoint")
	}
	rLogin, jLogin := do(http.MethodPost, "/api/session", cfg.OperatorToken, nil)
	tok, _ := jLogin["token"].(string)
	if rLogin.Code != 200 || !strings.HasPrefix(tok, tokenPrefix) {
		return newErr(3, "E_VERIFY", "session issuance failed")
	}
	// 2b) D04 /operator/* 兼容 <AUTH_TOKEN>，但 /api/* 只认操作员凭据。
	rLegacy, _ := do(http.MethodGet, cfg.URI+"/operator/sessions", cfg.AuthToken, nil)
	if rLegacy.Code != 200 {
		return newErr(3, "E_VERIFY", "D04 legacy operator path did not accept auth_token")
	}
	// 3) 签名会话可访问 /api/sessions 与 D04 /operator/sessions，并写入完整审计字段。
	rSess, _ := do(http.MethodGet, "/api/sessions", tok, nil)
	rD04, _ := do(http.MethodGet, cfg.URI+"/operator/sessions", tok, nil)
	if rSess.Code != 200 || rD04.Code != 200 {
		return newErr(3, "E_VERIFY", "session token rejected on valid route")
	}
	rRev, _ := do(http.MethodDelete, "/api/session", tok, nil)
	rAfter, _ := do(http.MethodGet, "/api/sessions", tok, nil)
	if rRev.Code != 200 || rAfter.Code != 401 {
		return newErr(3, "E_VERIFY", "revoked session token still accepted")
	}
	// 4) 审计回放按 action 与 result 过滤，确认操作者、操作会话与结果字段齐全。
	qRec, qObj := do(http.MethodGet, "/api/audit?action=sessions.list&result=ok", cfg.OperatorToken, nil)
	if qRec.Code != 200 || qObj["count"].(float64) < 2 {
		return newErr(3, "E_VERIFY", "audit replay query returned too few rows")
	}
	events, _ := qObj["events"].([]any)
	for _, item := range events {
		row := item.(map[string]any)
		if row["operator"] != cfg.OperatorName || row["operator_session"] == "" || row["action"] != "sessions.list" || row["result"] != "ok" || row["ts"] == "" {
			return newErr(3, "E_VERIFY", "audit row missing required fields")
		}
	}
	fmt.Println("selftest ok: operator_auth=1 role_isolation=1 audit_replay=1 revoke=1 no_socket=1")
	return nil
}

// main 支持离线自检或按 D04 TLS 证书启动 HTTPS 服务；证书路径不存在时退出 3。
func main() {
	cfg, help, ce := parseCLI(os.Args[1:])
	if help {
		fmt.Println("usage: operator认证审计.go --selftest | (--tls-cert <crt> --tls-key <key> --listen-host 127.0.0.1 --port 8443)")
		return
	}
	if ce != nil {
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		os.Exit(ce.Code)
	}
	if cfg.Selftest {
		if ce := runSelftest(cfg); ce != nil {
			fmt.Fprintf(os.Stderr, "selftest failed [%s]: %s\n", ce.Short, ce.Detail)
			os.Exit(ce.Code)
		}
		return
	}
	m, ce := newMiddleware(cfg)
	if ce != nil {
		fmt.Fprintf(os.Stderr, "fatal [%s]: %s\n", ce.Short, ce.Detail)
		os.Exit(ce.Code)
	}
	srv := &http.Server{
		Addr: net.JoinHostPort(cfg.ListenHost, strconv.Itoa(cfg.Port)), Handler: m,
		ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 10 * time.Second,
		WriteTimeout: 40 * time.Second, IdleTimeout: 60 * time.Second,
	}
	// 写超时 40 秒大于 D04 最大长轮询 30 秒；证书错误按 TLS/校验失败退出 3。
	if err := srv.ListenAndServeTLS(cfg.TLSCert, cfg.TLSKey); err != nil && !errors.Is(err, http.ErrServerClosed) {
		fmt.Fprintf(os.Stderr, "fatal [E_VERIFY]: https server stopped: %s\n", sanitizeLine(err.Error(), 120))
		os.Exit(3)
	}
}
```
条件：见卡头「前提与权限」与上方配置表；本段为 `operator认证审计.go` 第 9/9 段，需按段序与相邻段拼合成单文件后使用，运行或离线自检仅用于已授权隔离靶场。
检测/噪声：本段在 `--selftest`（或无网络自检参数）下不打开监听套接字、不产生外部网络流量；正常 HTTPS 服务模式下的网络与主机观测见下方「对应检测观测」。

## 预期行为与失败分支

下表列出本卡各场景的预期 HTTP 行为与审计结果。表中数值与字段均按代码静态推导和离线自检断言整理，不是靶场抓包记录；写卡时离线 `--selftest` 在临时目录返回退出码 0 与上文预期字符串，未连接任何外部监听端口。

| 场景 | 预期 HTTP / 输出 | 审计事件要点 | 失败分支 |
| --- | --- | --- | --- |
| 不带令牌访问 `/api/sessions` 或 `<URI>/operator/sessions` | `401`，头 `WWW-Authenticate: Bearer realm="cskf"`，体为 `error` 信封 `err="E_AUTH"`、`rc=4` | `result="denied"`、`operator=""`、`operator_session="unauthenticated"`、`action` 为对应路由动作 | 非受管未知路径不走审计，直接 `404 E_NOT_FOUND` |
| 带错误静态令牌访问 `/api/*` | `401`，`WWW-Authenticate` 追加 `error="invalid_token"` | `result="denied"`，日志不含错误令牌原文 | `err` 字段含短码与说明摘要，不含令牌值 |
| 拿 `<AUTH_TOKEN>` 访问 `/api/sessions`（与 `<OPERATOR_TOKEN>` 不同值） | `401 E_AUTH` | `result="denied"` | 两者配置成同值时视为同一令牌可通过；卡头前提要求不同值 |
| 拿 `<AUTH_TOKEN>` 访问 `<URI>/operator/sessions` | `200`（D04 v1 兼容路径） | `result="ok"`、`operator_session="static"` | 角色不符的 `/api/*` 严格路径仍拒绝 |
| 用 `<OPERATOR_TOKEN>` 调 `POST /api/session` | `200`，返回 `{"token":"ops1.…","expires_at":<秒>,"operator":"…"}` | `action="operator.session.issue"`、`result="ok"` | 用 `ops1.` 会话令牌换发新会话返回 `401 E_PERM`（`id.Signed` 分支，禁止无限自续期） |
| 用 `ops1.` 会话令牌调 `DELETE /api/session` 后再访问 `/api/sessions` | 吊销返回 `200 {"revoked":true}`；随后访问返回 `401 E_AUTH` | 吊销与后续拒绝各记一条，`operator_session` 为同一 `jti` | 对静态令牌调 `DELETE /api/session` 返回 `400 E_ARG`（静态令牌只能轮换环境变量重启） |
| `GET /api/audit?result=denied&limit=10` | `200 {"v":1,"count":n,"events":[...]}`，事件按时间升序且全部 `result=="denied"` | 本次查询自身的 `operator.audit.read` 审计在 `route` 返回后才追加，因此本次响应列表不含刚写入的这条查询记录 | `limit=0`、`limit=5000`、`result` 非三值或 `from_ms > to_ms` 返回 `400 E_ARG` |
| 审计目录被改为不可写后调用 `/api/sessions` | 业务响应仍为 `200` | 追加审计失败被忽略（教学简化），落盘缺失需靠文件系统监控或外部告警兜底 | 严格场景应在改造时改为写失败返回 `503` |
| `?access_token=<有效令牌>` 查询参数 | 忽略查询参数令牌，按无 Authorization 头处理返回 `401` | 不记录查询串中的令牌值 | 无 |
| 离线自检 `--selftest` | 退出码 0，stdout 为 `selftest ok: operator_auth=1 role_isolation=1 audit_replay=1 revoke=1 no_socket=1` | 写入 `os.MkdirTemp` 临时审计文件并在自检结束后清理 | 环境变量未设或两令牌相同，启动参数校验即失败，退出码非 0 |

## 对应检测观测

操作员认证与审计本身属于防守侧管理面行为，但其暴露的 HTTPS 监听、异常令牌爆破与跨通道调用在靶场流量与主机侧可观测。Web 协议承载的 C2 管理/控制流量对应 ATT&CK `T1071.001`（Application Layer Protocol: Web Protocols），相关映射口径见 [检测映射-C2网络](../../../../检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)、[C2流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。

- 网络与代理侧（Zeek / 反向代理 / 抓包）：观测到来自非回环地址（靶场私网内）对 `/api/session`、`/api/audit`、`<URI>/operator/*` 的密集请求；连续 401 且带 `WWW-Authenticate: Bearer realm="cskf"` 的固定间隔请求簇对应令牌猜测（攻击者爆破静态令牌不会产出有效审计身份，但每条都会留下 `operator_session="unauthenticated"` 的 `denied` 记录）。TLS 指纹为 Go 标准库 `crypto/tls` 客户端/服务端特征，证书为本地自签实验 CA。
- 主机与进程侧（Sysmon / EDR）：服务端 Go 进程监听本地高端口并打开 `./out/operator-audit.jsonl`（Sysmon Event ID 1 进程创建、Event ID 3 网络连接、Event ID 11 文件创建，采集配置参考 [Sysmon日志采集](../../../../检测响应/Sysmon日志采集/README.md)）。审计 JSONL 以 `0600` 权限写入，外部低权限账户读取失败；正常基线中操作员动作与 `operator` 字段一一对应，若同一 `operator_session` 在毫秒级突发大量不同 `action` 且伴随 `denied` 峰值，说明令牌泄露或脚本失控。
- 蓝队核查点：对照审计中的 `request_id` 与 D04 `http.request` 运行日志串联单次操作；审计文件本身只记动作与结果，不含令牌与载荷明文，检查者不应把令牌写回审计查询参数来“方便过滤”。

## 清理与回滚

1. 在服务端前台进程按 `Ctrl+C`（或发送 `SIGTERM`）停止进程；`http.Server` 收到退出信号后在 5 秒内执行 `Shutdown(ctx)`。
2. 删除临时编译二进制 `opauth`（或 `opauth.exe`）、自检临时目录残留与靶场生成的 `./out/operator-audit.jsonl`（清理前如需留存证据，先归档到靶场证据目录并计算 SHA-256）。删除操作只针对本卡输出文件，不影响知识库内其他材料。
3. 轮换在实验中使用过的 `<OPERATOR_TOKEN>` 与 `<AUTH_TOKEN>`（例如重新生成 32 字节随机十六进制串），清除 shell 环境变量（PowerShell `Remove-Item Env:CSKF_OPERATOR_TOKEN`）与临时 JSON 配置文件；自签测试私钥不入库，实验结束后连同证书目录一并删除或仅保留本地未入库目录。
4. 回滚到未拆分操作员令牌模式：将 `<OPERATOR_TOKEN>` 置为与 `<AUTH_TOKEN>` 相同或改用 `<URI>/operator/*` 兼容入口即可恢复 D04 v1 单令牌口径，无需修改路径与字段；吊销全部已签发 `ops1.` 会话令牌的最简办法是重启进程（吊销表为内存表，进程退出即清空，旧签名令牌只要未过期且密钥未变仍有效——若怀疑令牌泄露，必须同时更换 `<OPERATOR_TOKEN>`，使派生签名密钥失效）。

## 来源与许可

本文代码与文字为本项目原创，采用 MIT 许可。规范依据来自本仓库既有文档与公开标准，写卡核对/取得日期为 2026-12-24；未复制第三方 C2 框架源码。

- [API契约](API契约.md)（R-C2X-D04，本仓库当前 main 工作区版本，取得日期 2026-12-24，MIT）：第 1.4 节鉴权与恒定时间比较、第 1.6 节错误短码与 `error` 信封、第 1.7 节日志字段、第 7 节 `<URI>/operator/*` 与 `<OPERATOR_TOKEN>` 拆分预留、第 8 节表字段。适用条件：v1 信封与状态码语义。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03，本仓库工作区版本，取得日期 2026-12-24，MIT）：第 2 节信封字段与第 6 节 `error` 信封格式。适用条件：HTTP JSON 文本承载。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02，本仓库工作区版本，取得日期 2026-12-24，MIT）：第 2 节配置注入、第 4 节 JSON Lines 日志字段、第 5 节退出码与短码分类。
- [自研HTTPC2服务端](自研HTTPC2服务端.md)（R-C2X-95，2026-12-24，MIT）与 [操作端命令行](../implant/操作端命令行.md)（R-C2X-145，2026-12-24，MIT）：Go 标准库 HTTPS 服务端骨架、`ListenAndServeTLS` 超时设置与 `/api/sessions`、`/api/tasks` 客户端路径参考。95 的注册/轮询简化口径与 D04 不同，本卡未沿用其端点简化。
- RFC 8259（JSON，https://www.rfc-editor.org/rfc/rfc8259）、RFC 6750 §3（Bearer 错误响应头，https://www.rfc-editor.org/rfc/rfc6750）、RFC 9110 §15.5.2（401 与 `WWW-Authenticate`，https://www.rfc-editor.org/rfc/rfc9110）、Go 1.22 标准库 `crypto/hmac`、`crypto/subtle` 与 `net/http` 文档（https://go.dev/doc/ ，MIT/BSD 类开源许可文档引用）：取得日期 2026-12-24，仅作接口与 API 语义核对引用。各 RFC 版权归 IETF Trust 所有。
