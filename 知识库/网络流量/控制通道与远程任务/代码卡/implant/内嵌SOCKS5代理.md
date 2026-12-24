# 内嵌 SOCKS5 代理（R-C2X-137）
语言/运行时：C++17（MSVC x64，单文件 `内嵌SOCKS5代理.cpp`） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621（`winsock2.h`、`ws2tcpip.h`、`windows.h`）、`ws2_32.lib`、MSVC 19.3x（VS 2022 x64 工具集）`cl` ｜ 前提与权限：仅已授权隔离靶场；普通用户权限；监听仅回环（默认 `127.0.0.1:1080`），由操作端经控制通道接入；凭据只经 `CSKF_PROXY_USER`/`CSKF_PROXY_PASS` 环境变量注入，不得对外网开放 ｜ 动作：`WSAStartup → socket(AF_INET, SOCK_STREAM)（::1 时 AF_INET6）→ bind(<SOCKS_HOST>:<SOCKS_PORT>) → listen → select accept 入队 → 握手读 VER/NMETHODS/METHODS 回 05 00 或 05 02 并做 01 UNAME PASS 子协商 → 请求 VER=5 CMD=1 RSV=0 ATYP=1/3/4 → getaddrinfo → 非阻塞 connect + select/SO_ERROR → 回 REP（00/01/03/04/05/07/08）→ select 双向转发 8 KiB 缓冲 + shutdown(SD_SEND) 半关闭 → CMD=2/3 回 07 并关闭 → closesocket 释放槽位` ｜ 占位符：`<SOCKS_HOST>`、`<SOCKS_PORT>`、`<PROXY_USER>`、`<PROXY_PASS>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-137，给出完整可构建的 C++17 单文件程序 `内嵌SOCKS5代理.cpp`（UTF-8 无 BOM）。程序是嵌入在目标主机进程里、只监听本机回环地址的 SOCKS5 服务端：它接受客户端（实际场景中通常是操作端经控制通道转发进来的多路连接）的问候与方法协商，按配置选择无认证 `05 00` 或 RFC 1929 用户名口令 `05 02`；解析 `VER=5 CMD=1 RSV=0 ATYP` 请求（IPv4、域名、IPv6），用 `getaddrinfo` 解析、以非阻塞 `connect` 建连并按结果回 `REP`，成功后用 `select` 驱动 8 KiB 缓冲的双向转发，并在任一侧读完时用 `shutdown(SD_SEND)` 做半关闭。用途是让防守方与学习者在隔离靶场中理解内部代理的完整生命周期，并观测其监听端口、进程归属、协议字段、经控制通道的多路复用连接图与内网扇出。

边界与约束：

- 仅用于已授权隔离靶场。`<SOCKS_HOST>` 只接受回环 IP 字面量（`127.0.0.0/8` 或 `::1`），拒绝 `0.0.0.0`、非回环私网地址与主机名；默认 `127.0.0.1:1080`。外部主机不能直接连入，操作端须经控制通道接入后转发到该回环端口。
- 凭据 `<PROXY_USER>`/`<PROXY_PASS>` 只能从环境变量 `CSKF_PROXY_USER`/`CSKF_PROXY_PASS` 读取：两者皆空进入无认证 `05 00` 模式（仅限隔离靶场且位于控制通道之后）；两者都非空（各 1–255 字节）进入 RFC 1929 `05 02` 模式；只设一项或 JSON/命令行出现凭据一律退出 1。服务端绝不从 `05 02` 回退到 `05 00`，日志不输出凭据，比较后立即清零暂存缓冲。
- 只处理 `CMD=1` CONNECT。`CMD=2` BIND、`CMD=3` UDP ASSOCIATE 及任意非 `CONNECT` 命令立即回 `REP=0x07` 并关闭连接；未知 `ATYP` 回 `0x08` 并关闭；不打开 UDP 套接字、不监听第二个端口。
- 程序不改系统代理、注册表、服务、计划任务或防火墙，只绑定一个回环 TCP 监听口并向授权靶场目标发起 TCP 出站连接。卡内示例只用 `127.0.0.1`、`lab.test` 保留测试域名、自建测试服务与占位符，不含真实域名、公网 IP、真实凭据、令牌或密钥。
- 每连接上下文含 `client`/`upstream` fd、状态机状态与单调分配的 `streamId`（中转流 ID）；`streamId` 写入每条日志的 `msg`，供与 [操作端 SOCKS5 中继卡](../代理链/SOCKS5中继握手与转发.md)（R-C2X-108）按流 ID 对接记录。两卡代码互不依赖，本卡不实现控制通道复用本身。
- 配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。本卡为静态编写并核对 RFC 1928/1929、Winsock 文档与 D02 约定，**未编译、未运行、未做回环实测与抓包**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **单线程 `select` 状态机与 accept 入队**。监听套接字由 `socket → bind → listen` 建立并设为非阻塞；`select` 就绪时 `accept` 循环取完队列，每条连接占一个 `Conn` 槽位（64 个，`FD_SETSIZE` 在包含 `winsock2.h` 前放大为 256，避免 Windows 固定容量 `fd_set` 溢出）。槽位记录 `client`/`upstream` fd、`state`、`streamId`、阶段缓冲与超时；槽位满时立即 `closesocket` 新连接并记 `client.limit`（`rc=2`、`E_RATE_LIMIT`），不排队等待。连接结束统一经 `closeConnection` 关闭两端套接字、清零凭据暂存并重置上下文，`slot` 才可复用。
2. **监听只回环**。`parseLoopbackHost` 用 `inet_pton` 判定：IPv4 首字节为 127 才接受，IPv6 仅接受 `::1`；主机名、`0.0.0.0`、`::`、`10.x` 等私网地址一律退出 1（`E_ARG`）。`bind` 返回 `WSAEACCES` 退出 4（`E_PERM`），端口占用或其他非权限错误退出 2（`E_NET`）；不设 `SO_REUSEADDR`，避免 Windows 上端口被占用时仍绑定成功。
3. **问候与方法选择**。`advanceHandshake` 分阶段读满：先 `VER NMETHODS`（`VER!=5` 不回帧直接关闭并记 `greeting.failed`，`NMETHODS=0` 也关闭），再读 `NMETHODS` 字节方法列表。`chooseMethod` 认证模式只找 `0x02`，无认证模式只找 `0x00`；找到即回 `05 <方法>`，找不到回 `05 FF` 并关闭（`auth.failed`，`rc=4`）。绝不在认证模式下接受 `0x00`，也不在无认证模式下接受 `0x02`。
4. **RFC 1929 子协商与凭据处理**。子协商请求为 `01 ULEN UNAME PLEN PASS`：`VER` 必须为 `0x01`、`ULEN`/`PLEN` 为 1–255，畸形或空长度回 `01 01` 并关闭；用户口令以 `constantTimeEquals` 分别比较（两次都比较后按位与，不短路），成功回 `01 00` 并进入请求阶段，失败回 `01 01` 关闭并记 `auth.failed`（`rc=4`、`E_AUTH`）。`userBuf` 与 `inBuf` 在 `closeConnection` 中 `SecureZeroMemory`，日志只记 `creds=env:***` 或 `none`。该常量时间比较仅用于教学演示，不构成密码学证明。
5. **请求解析与边界**。先读 4 字节 `VER CMD RSV ATYP`：`VER!=5` 直接关闭；`CMD!=1`（含 `2` BIND、`3` UDP ASSOCIATE）立即回 `REP=0x07` 并关闭，不再读取残留地址字节；`ATYP` 不是 `1/3/4` 回 `0x08` 并关闭。`RSV` 按 RFC 1928 忽略。`ATYP=3` 域名先读 1 字节长度（0 回 `0x01` 关闭），再读域名并校验 ASCII 标签规则（1–253 字符、标签 1–63、仅字母数字连字符、首尾非连字符），非法回 `0x01` 关闭。端口 2 字节大端，0 回 `0x01` 关闭。
6. **`getaddrinfo` 与非阻塞 `connect`**。请求解析完成即按 `ATYP` 限定地址族调用 `getaddrinfo`（失败回 `REP=0x04`、记 `connect.failed`），依次尝试候选地址：`socket` 失败或 `connect` 立即失败继续下一个；`connect` 返回 0 立即成功；返回 `WSAEWOULDBLOCK`/`WSAEINPROGRESS` 进入 `kConnecting`，由 `select` 的写集合与异常集合就绪后读 `SO_ERROR` 判定。`REP` 映射固定为：`00` 成功、`01` 一般失败、`03` 网络不可达（`WSAENETUNREACH`/`WSAENETDOWN`）、`04` 主机不可达（`WSAEHOSTUNREACH`/`WSAEHOSTDOWN`/`WSAETIMEDOUT`）、`05` 连接被拒（`WSAECONNREFUSED`）、`07` 命令不支持、`08` 地址类型不支持；超时归入 `04` 并保留短码 `E_TIMEOUT`（不使用 RFC `0x06`）。成功帧的 `BND.ADDR/BND.PORT` 取自上游 `getsockname`（IPv4 10 字节、IPv6 22 字节），取不到回 `0.0.0.0:0`。超时：握手+请求 10 s、非阻塞 connect 5 s、转发空闲 120 s。
7. **8 KiB 双向缓冲、半关闭与背压**。转发态每连接两条独立 8 KiB 缓冲：`c2u` 暂存客户端→上游、`u2c` 暂存上游→客户端。仅当某方向缓冲为空时才在 `select` 中把源端加入读集合（满缓冲即暂停读取形成背压）；目的端可写或缓冲非空时循环 `send`，短写保留 `off/len` 待下次续写。任一侧 `recv` 返回 0 只置对应读 EOF：等该方向缓冲清空后对目的端 `shutdown(SD_SEND)` 发 FIN，保留反向流量继续回包；两侧都 EOF 且两条缓冲都清空才 `closesocket` 释放槽位并记 `session.done`（正常 `rc=0`）。半关闭不提前关闭整条连接，否则会截断反向响应。
8. **中转流 ID 与日志对接**。`streamId` 在 accept 时从 `g_nextStreamId` 单调分配，写入 `accept.ok`/`auth.ok`/`connect.ok`/`connect.failed`/`request.rejected`/`session.done`/`timeout` 的 `msg`（形如 `stream=3`）。操作端按同一流 ID 对照中继卡日志（Go 中继卡用 `tg_id` 类通道标识）记录请求与响应；本卡的每条会话日志同时带 `remote_addr`（客户端 `IP:端口`）、`bytes`（双向已转发字节之和）与 `duration_ms`。

## 配置、占位符与日志

占位符按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）第 2 节命名与四层注入 `命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏`；下表只列本卡用到的 6 项。`<SOCKS_HOST>`、`<SOCKS_PORT>`、`<PROXY_USER>`、`<PROXY_PASS>` 来自清单行 R-C2X-137，尚未登记进 D02 固定占位符表，本卡按 D02 命名规则在卡内声明（跨卡复用前应先登记并同步术语表）；凭据两项按 D02 secret 规则禁止 JSON 非空值、命令行与编译宏。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SOCKS_HOST>`（清单行声明） | ip，默认 `127.0.0.1` | `socks_host` | `CSKF_SOCKS_HOST` | `CSKF_SOCKS_HOST_DEFAULT` | `--socks-host` | 监听地址；仅接受回环 IP 字面量 `127.0.0.0/8` 或 `::1`；拒绝 `0.0.0.0`、`::`、私网非回环与主机名；格式不符退出 1 |
| `<SOCKS_PORT>`（清单行声明） | uint16，默认 `1080` | `socks_port` | `CSKF_SOCKS_PORT` | `CSKF_SOCKS_PORT_DEFAULT` | `--socks-port` | 监听端口 1–65535；非特权环境建议 ≥1024；被占用退出 2，权限被拒退出 4 |
| `<PROXY_USER>`（清单行声明，secret） | secret，无默认（无认证模式为空） | 禁止非空（出现非空退出 1） | `CSKF_PROXY_USER`（唯一来源） | 禁止 | 禁止 | 1–255 字节，运行时注入；与口令成对；仅认证模式使用；日志不输出，记 `***` |
| `<PROXY_PASS>`（清单行声明，secret） | secret，无默认（无认证模式为空） | 禁止非空（出现非空退出 1） | `CSKF_PROXY_PASS`（唯一来源） | 禁止 | 禁止 | 1–255 字节，不修剪空白、不写日志/自检输出、不编译进宏；比较后清零缓冲 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容；未知字段只记数量 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

程序自有选项：`--selftest`（纯内存辅助函数自检，不创建套接字、不解析 DNS、不监听）、`--help`（打印用法，不初始化 Winsock、不读配置）。不提供超时/并发命令行参数，超时为编译期常量（握手+请求 10 s、connect 5 s、转发空闲 120 s），并发上限 64。

错误分类：未知/缺值参数、显式 `--proxy-user`/`--proxy-pass`、显式 `--config`/`CSKF_CONFIG` 不存在、JSON 中非空凭据、凭据只设一项或超 255 字节、监听主机非回环字面量、端口越界、`log_level` 非枚举、命令行端口非十进制退出 1（`E_ARG`）；JSON 空、超 1 MiB、含 BOM、非 UTF-8、语法错、重复键、顶层非对象、尾随内容退出 3（`E_JSON`）；JSON 字段类型或数字形式不符、环境变量端口数字词法错误退出 3（`E_VERIFY`）；配置文件读取被拒退出 4（`E_PERM`）；`WSAStartup`、`socket`、`bind`（非权限）、`listen`、运行期 `select` 失败退出 2（`E_NET`）；`bind` 返回 `WSAEACCES` 退出 4（`E_PERM`）；`main` 未预期异常退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（合法 RFC 8259 JSON，`jq -e . cskf.json >/dev/null` 校验；凭据不在该文件内）：

```json
{
  "socks_host": "127.0.0.1",
  "socks_port": 1080,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；无认证模式保持 `CSKF_PROXY_USER`/`CSKF_PROXY_PASS` 均未设置，认证模式在当前 shell 临时设置 `CSKF_PROXY_USER='<PROXY_USER>'` 与 `CSKF_PROXY_PASS='<PROXY_PASS>'`（不回显到日志/配置文件）；使用后删除。
检测/噪声：读取配置文件只产生只读文件访问，不产生监听或网络流量；`config.loaded` 只记监听地址、端口、方法码、`creds=none|env:***`、日志级别与是否加载 JSON，不打印凭据；未知字段只记数量。

`stderr` 按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，每行一个完整对象（≤4 KiB，不写 `null` 占位）。固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `embedsocks`）、`event`、`session_id`（空串 `""`）、`task_id`（空串 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选字段 `err`（`短码: 原因`，≤256 字符）、`remote_addr`（客户端或对端 `IP:端口`，IPv6 用 `[IP]:端口`）、`bytes`（`session.done` 为双向已转发字节之和，握手/拒绝阶段省略）、`duration_ms`。事件名：`config.default_missing`、`config.unknown`、`config.loaded`、`wsa.ready`、`listen.ok`、`accept.ok`（DEBUG）、`accept.failed`、`client.limit`、`greeting.failed`、`auth.ok`、`auth.failed`、`request.rejected`、`connect.ok`、`connect.failed`、`timeout`、`session.done`、`selftest.ok`、`server.stop`、`fatal`。一条虚构的成功流程日志示例（时间戳、端口、字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"embedsocks","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: listen=127.0.0.1:1080 method=0x00 creds=none log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.210Z","level":"INFO","component":"embedsocks","event":"listen.ok","session_id":"","task_id":"","rc":0,"msg":"SOCKS5 listening: 127.0.0.1:1080 method=0x00"}
{"ts":"2026-12-23T08:00:00.420Z","level":"INFO","component":"embedsocks","event":"connect.ok","session_id":"","task_id":"","rc":0,"msg":"upstream connected: stream=1 target=127.0.0.1:8080","remote_addr":"127.0.0.1:51432","duration_ms":1}
{"ts":"2026-12-23T08:00:00.950Z","level":"INFO","component":"embedsocks","event":"session.done","session_id":"","task_id":"","rc":0,"msg":"session ended: stream=1 reason=relay finished","remote_addr":"127.0.0.1:51432","bytes":128,"duration_ms":551}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，用 `jq -c .` 校验，实验结束删除，不提交入库。
检测/噪声：这些 JSONL 是程序自产审计记录，不是系统网络/主机遥测；日志中不含口令明文、完整载荷与目标响应正文，`remote_addr` 与 `msg` 只含会话标识、事件结果与地址端口。

常驻服务进程退出码与会话内日志 `rc` 分开看：单个客户端认证失败、请求被拒、连接失败或转发错误只结束该会话（日志 `rc` 非 0 并回对应 SOCKS 应答），主进程继续监听；只有启动失败、监听/`select` 异常、未捕获异常或收到控制台停止事件才结束进程。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；Ctrl+C/Ctrl+Break 等控制台事件置停止标志后关闭监听与活动会话并退出 |
| 1 | `E_ARG` | 未知参数/缺值；显式 `--proxy-user`/`--proxy-pass`；显式 `--config`（或 `CSKF_CONFIG`）不存在；JSON 中 `proxy_user`/`proxy_pass` 非空；凭据只设一项或超 255 字节；监听主机非回环字面量、端口越界、`log_level` 非枚举、命令行端口非十进制 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | `WSAStartup(2.2)` 失败、`socket`/`bind`（非权限）/`listen` 失败或运行期非停机 `select` 失败（`E_NET`）；`main` 兜底标准/未知异常（`E_INTERNAL`）。会话级连接/转发失败与超时只记日志 `rc=2`（`E_NET`/`E_TIMEOUT`），不退出进程 |
| 3 | `E_JSON` / `E_VERIFY` | 配置空、超 1 MiB、含 BOM、非 UTF-8、语法错、重复键、顶层非对象、尾随内容（`E_JSON`）；JSON 已知字段类型/数字形式不符或环境变量 `CSKF_SOCKS_PORT` 非十进制（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被拒、`bind` 返回 `WSAEACCES`（进程退出 4，`E_PERM`）；会话级认证失败记 `auth.failed` `rc=4`（`E_AUTH`）或畸形子协商 `rc=3`（`E_VERSION`），进程继续监听 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 内嵌SOCKS5代理.cpp ws2_32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `内嵌SOCKS5代理.exe`，编译产物不提交；源码内另有 `#pragma comment(lib, "ws2_32.lib")`）。

校验：`内嵌SOCKS5代理.exe --selftest && jq -e . cskf.json >/dev/null`（纯内存断言通过时 stdout 打印 `selftest ok: ... network_io=0`、退出码 0；不监听、不联网；以上命令为交付校验步骤，本卡撰写环境未执行，故证据状态保持 `文档核对`）。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// 内嵌SOCKS5代理.cpp 第 n/13 段` 标注注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `内嵌SOCKS5代理.cpp`，保存为 UTF-8 无 BOM。段边界落在函数或类型边界；注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节编写，只写用途、约束、字节偏移与失败走向。

### 1. 文件头、编译期默认值、协议常量与连接上下文

本段给出 `内嵌SOCKS5代理.cpp` 的编译前提、头文件、编译期默认宏、协议常量与 `CardError`；`Config` 保存四条占位符合并结果（凭据仅在认证模式非空），`Conn` 是每连接上下文（fd、状态、中转流 ID、8 KiB 双向缓冲与超时），全局数组保存 64 个槽位与监听套接字。`FD_SETSIZE` 必须在包含 `winsock2.h` 前定义，否则 Windows 固定容量 `fd_set` 只有 64 项。

```cpp
// 内嵌SOCKS5代理.cpp 第 1/13 段：文件头、编译期默认值、协议常量与连接上下文
// 内嵌 SOCKS5 代理服务端（R-C2X-137）：仅限已授权隔离靶场，监听回环，由操作端经控制通道接入。
// 协议依据 RFC 1928（SOCKS5）与 RFC 1929（用户名口令子协商）；转发基于 select 与 8 KiB 双向缓冲。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--socks-host、--socks-port、--log-level、--selftest、--help；
//       凭据只从环境变量 CSKF_PROXY_USER/CSKF_PROXY_PASS 注入，两者皆空时为无认证 05 00 模式。
// 依赖：Windows SDK 10.0.22621（winsock2.h、ws2tcpip.h、windows.h）与 ws2_32.lib，MSVC 19.3x x64。
// 输出：stderr 上 D02 第 4 节 JSON Lines，stdout 上 --help/--selftest 摘要；退出码 0–4 按 D02 第 5.1 节。
// FD_SETSIZE 必须在包含 winsock2.h 前放大：Windows 的 fd_set 是固定容量数组，默认仅 64 个套接字。
#define FD_SETSIZE 256
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define _CRT_SECURE_NO_WARNINGS
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <algorithm>
#include <cctype>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <string>
#include <vector>
#ifdef _MSC_VER
#pragma comment(lib, "ws2_32.lib")
#endif

// 编译期默认宏（D02 第四层）：只放回环地址与非秘密默认值；凭据禁止编译进源码。
#ifndef CSKF_SOCKS_HOST_DEFAULT
#define CSKF_SOCKS_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_SOCKS_PORT_DEFAULT
#define CSKF_SOCKS_PORT_DEFAULT 1080
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif

namespace {
// 运行上限：并发槽位 64 个（每连接 2 个 fd，FD_SETSIZE 256 足够）、单向缓冲 8 KiB、各阶段超时。
constexpr int kMaxConns = 64;
constexpr size_t kRelayBuf = 8192;
constexpr DWORD kSelectSliceMs = 200;
constexpr uint64_t kHandshakeTimeoutMs = 10000;
constexpr uint64_t kConnectTimeoutMs = 5000;
constexpr uint64_t kRelayIdleMs = 120000;
constexpr size_t kMaxConfigBytes = 1048576;

// SOCKS5/RFC 1929 协议常量：字段位置见各段注释，集中声明避免魔数散落。
constexpr uint8_t kSocksVer = 0x05;       // 握手/请求的 VER 字节
constexpr uint8_t kMethodNoAuth = 0x00;   // 方法 0x00：无需认证
constexpr uint8_t kMethodUserPass = 0x02; // 方法 0x02：RFC 1929 用户名口令
constexpr uint8_t kMethodNone = 0xFF;     // 方法应答 0xFF：无可接受方法
constexpr uint8_t kCmdConnect = 0x01;     // CMD 0x01：CONNECT
constexpr uint8_t kAtypIPv4 = 0x01;
constexpr uint8_t kAtypDomain = 0x03;
constexpr uint8_t kAtypIPv6 = 0x04;
constexpr uint8_t kRepOk = 0x00;
constexpr uint8_t kRepGeneralFail = 0x01;
constexpr uint8_t kRepNetUnreach = 0x03;
constexpr uint8_t kRepHostUnreach = 0x04;
constexpr uint8_t kRepRefused = 0x05;
constexpr uint8_t kRepCmdNotSupported = 0x07;
constexpr uint8_t kRepAtypNotSupported = 0x08;

// CardError：受控错误；code 为 D02 退出码 0–4，shortCode 为 E_* 短码，detail 不含凭据。
struct CardError : std::exception {
  int code;
  const char* shortCode;
  std::string detail;
  CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};

// State：单连接状态机；握手、认证、请求阶段按固定字节数分阶段读取，之后进入非阻塞连接或转发。
enum class State {
  kGreetingHeader, kGreetingMethods, kAuthHeader, kAuthUname, kAuthPlen, kAuthPass,
  kReqHeader, kReqAddr, kReqPort, kConnecting, kRelay
};

// Config：四层合并与校验后的运行参数；凭据只在认证模式非空，日志永不输出其值。
struct Config {
  std::string socksHost = CSKF_SOCKS_HOST_DEFAULT;
  uint16_t socksPort = CSKF_SOCKS_PORT_DEFAULT;
  std::string logLevel = CSKF_LOG_LEVEL_DEFAULT;
  bool authRequired = false;
  std::string user, pass;
  bool jsonLoaded = false;
};

// Conn：每连接上下文；含 fd、状态、所属中转流 ID、8 KiB 双向缓冲与超时字段。
// streamId 在 accept 时单调分配并写入日志 msg，供操作端 SOCKS5 中继卡（R-C2X-108）按流 ID 对接。
struct Conn {
  bool used = false;
  int slot = -1;
  uint64_t streamId = 0;
  SOCKET client = INVALID_SOCKET;
  SOCKET upstream = INVALID_SOCKET;
  State state = State::kGreetingHeader;
  uint8_t inBuf[512] = {};    // 握手/认证/请求阶段的分阶段输入
  size_t inLen = 0;
  size_t aux = 0;             // 阶段辅助长度：NMETHODS、ULEN、PLEN、域名长度
  uint8_t userBuf[256] = {};  // 认证用户名暂存，比较后立即清零
  size_t userLen = 0;
  uint8_t atyp = 0;
  char targetHost[260] = {};  // 日志用目标（数字 IP 或域名），不含凭据
  uint16_t targetPort = 0;
  uint8_t c2u[kRelayBuf] = {}; // 客户端 → 上游待发送缓冲（8 KiB）
  size_t c2uOff = 0, c2uLen = 0;
  uint8_t u2c[kRelayBuf] = {}; // 上游 → 客户端待发送缓冲（8 KiB）
  size_t u2cOff = 0, u2cLen = 0;
  bool clientReadEof = false, upstreamReadEof = false;
  bool upstreamSendClosed = false, clientSendClosed = false;
  uint64_t bytesUp = 0, bytesDown = 0;
  uint64_t deadline = 0;     // 握手/请求或 connect 截止时刻（GetTickCount64 毫秒）
  uint64_t lastActivity = 0; // 转发阶段最近一次成功收发时刻，用于空闲超时
  uint64_t startTick = 0;
  std::string peerAddr;      // 客户端对端 IP:端口
};

// 全局帧级状态：连接槽表、流 ID 计数器、监听套接字、停止标志与日志阈值。
Conn g_conns[kMaxConns];
uint64_t g_nextStreamId = 1;
SOCKET g_listen = INVALID_SOCKET;
volatile LONG g_stop = 0;
int g_logLevel = 1; // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，仅绑定回环地址；`FD_SETSIZE` 等宏在包含 `winsock2.h` 前定义。
检测/噪声：无独立行为，随主流程（配置合并、监听与连接处理）触发；本段只有编译期声明与静态存储，不产生文件、进程、内存或网络事件。

### 2. JSON Lines 日志、时间与协议无关辅助

本段实现 `stderr` 上的 D02 日志与基础辅助：`levelOf` 解析级别枚举，`jsonEscape` 转义消息字段，`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`emitLog` 按 `g_logLevel` 过滤并输出固定字段行（`component` 固定 `embedsocks`，`session_id`/`task_id` 恒空串）；`wsaErrName`/`hexByte`/`formatPeer` 服务日志展示，`constantTimeEquals` 做不提前返回的凭据比较，`parseU64` 严格解析端口十进制值。

```cpp
// 内嵌SOCKS5代理.cpp 第 2/13 段：JSON Lines 日志、时间与协议无关辅助
// levelOf：级别名映射 0..3；未知返回 -1，供配置校验归 E_ARG 或日志入口丢弃。
int levelOf(const char* s) {
  if (!std::strcmp(s, "DEBUG")) return 0;
  if (!std::strcmp(s, "INFO")) return 1;
  if (!std::strcmp(s, "WARN")) return 2;
  if (!std::strcmp(s, "ERROR")) return 3;
  return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，输出不含外层引号；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
  std::string out;
  for (unsigned char c : s) {
    if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
    else if (c >= 0x20) out += static_cast<char>(c);
    else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
  }
  return out;
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）；gmtime_s 失败概率极低，不做回退。
std::string utcNow() {
  auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                std::chrono::system_clock::now().time_since_epoch()).count();
  std::time_t sec = static_cast<std::time_t>(ms / 1000);
  std::tm utc{}; gmtime_s(&utc, &sec);
  char b[40];
  std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
  return b;
}
// emitLog：按 D02 第 4 节输出单行 JSON Lines 到 stderr；低于 g_logLevel 丢弃，写失败不影响退出码。
// 固定 component=embedsocks、session_id/task_id 空串；可选字段仅在提供时输出，不写 null 占位。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr,
             const std::string& remote = std::string(), long long bytes = -1,
             long long durationMs = -1) {
  // 阈值过滤：低于当前级别的消息直接丢弃
  if (lvl < g_logLevel) return;
  std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
      "\",\"component\":\"embedsocks\",\"event\":\"" + event +
      "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
      ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
  // 可选 err 与 remote_addr 非空才输出；限长 256/128 字符防日志膨胀
  if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
  if (!remote.empty()) line += ",\"remote_addr\":\"" + jsonEscape(remote.substr(0, 128)) + "\"";
  if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
  if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
  std::fprintf(stderr, "%s\n", (line + "}").c_str());
  std::fflush(stderr);
}
// wsaErrName：把常见 Winsock 错误码转固定名称文本；未知码返回 "WSAError"。
const char* wsaErrName(int e) {
  switch (e) {
    case WSAECONNREFUSED: return "WSAECONNREFUSED";
    case WSAENETUNREACH: return "WSAENETUNREACH";
    case WSAEHOSTUNREACH: return "WSAEHOSTUNREACH";
    case WSAETIMEDOUT: return "WSAETIMEDOUT";
    case WSAEWOULDBLOCK: return "WSAEWOULDBLOCK";
    case WSAECONNRESET: return "WSAECONNRESET";
    case WSAECONNABORTED: return "WSAECONNABORTED";
    case WSAEADDRINUSE: return "WSAEADDRINUSE";
    case WSAEADDRNOTAVAIL: return "WSAEADDRNOTAVAIL";
    case WSAEACCES: return "WSAEACCES";
    case WSAENOTSOCK: return "WSAENOTSOCK";
    case WSAEINTR: return "WSAEINTR";
    default: return "WSAError";
  }
}
// hexByte：1 字节转两位大写十六进制，用于日志中 REP/CMD/ATYP 字段展示。
std::string hexByte(uint8_t v) {
  char b[8]; std::snprintf(b, sizeof(b), "%02X", v); return b;
}
// formatPeer：把 accept 对端地址转为 IP:端口；IPv6 用 [IP]:端口，失败返回 "unknown"。
std::string formatPeer(const sockaddr_storage& ss) {
  int len = (ss.ss_family == AF_INET) ? static_cast<int>(sizeof(sockaddr_in))
            : (ss.ss_family == AF_INET6 ? static_cast<int>(sizeof(sockaddr_in6)) : 0);
  if (len == 0) return "unknown";
  char host[64] = {}, serv[16] = {};
  // getnameinfo 只取数值形式，避免为日志触发反向 DNS 解析
  if (getnameinfo(reinterpret_cast<const sockaddr*>(&ss), len, host, sizeof(host),
                  serv, sizeof(serv), NI_NUMERICHOST | NI_NUMERICSERV) != 0)
    return "unknown";
  return ss.ss_family == AF_INET6 ? std::string("[") + host + "]:" + serv
                                  : std::string(host) + ":" + serv;
}
// nowMs：取 GetTickCount64 单调毫秒，供超时判断与耗时统计使用。
uint64_t nowMs() { return static_cast<uint64_t>(GetTickCount64()); }
// constantTimeEquals：按最大长度逐字节累计差异且不提前返回；用于用户名口令比较，不构成密码学证明。
bool constantTimeEquals(const char* a, size_t alen, const std::string& b) {
  size_t n = alen > b.size() ? alen : b.size();
  volatile unsigned char diff = static_cast<unsigned char>(alen != b.size() ? 1 : 0);
  for (size_t i = 0; i < n; ++i) {
    // 超出各自长度的位置补 0，使总循环次数只取决于较长输入
    unsigned char x = i < alen ? static_cast<unsigned char>(a[i]) : 0;
    unsigned char y = i < b.size() ? static_cast<unsigned char>(b[i]) : 0;
    diff = static_cast<unsigned char>(diff | (x ^ y));
  }
  return diff == 0;
}
// parseU64：严格解析十进制无符号整数；空串、符号、空白、非数字或溢出返回 false。
bool parseU64(const char* s, uint64_t& out) {
  if (!s || !*s) return false;
  uint64_t v = 0;
  for (const char* p = s; *p; ++p) {
    if (*p < '0' || *p > '9') return false;
    uint64_t d = static_cast<uint64_t>(*p - '0');
    // 乘 10 前检查溢出，避免大数回绕绕过端口上界校验
    if (v > (UINT64_MAX - d) / 10) return false;
    v = v * 10 + d;
  }
  out = v; return true;
}
```
条件：见卡头前提；本段另需 `stderr` 可写；`emitLog` 写失败不改变程序退出码与流程，日志不含凭据、完整载荷与目标响应正文。
检测/噪声：无独立行为，随主流程（配置、监听、握手、连接与转发各阶段）触发；日志是本程序自产记录而非系统遥测，重定向到文件时由调用方 shell 创建与写入。

### 3. 命令行选项、用法文本与路径宽字符转换

本段定义 `Options` 并实现 `parseArgs`：识别 `--config`、`--socks-host`、`--socks-port`、`--log-level`、`--selftest`、`--help`，显式拒绝 `--proxy-user`/`--proxy-pass`（凭据不得出现在命令行），未知选项或缺值抛 `E_ARG`。`usage` 只打印选项与凭据注入方式，`toWideAnsi` 把 ANSI 路径转为 `_wfopen_s` 需要的宽字符。

```cpp
// 内嵌SOCKS5代理.cpp 第 3/13 段：命令行选项、用法文本与路径宽字符转换
// Options：命令行显式层；has* 标记字段是否由命令行提供，决定四层合并时能否覆盖下层。
struct Options {
  std::string configPath;
  bool explicitConfig = false;
  std::string socksHost; bool hasSocksHost = false;
  std::string socksPortText; bool hasSocksPort = false;
  std::string logLevel; bool hasLogLevel = false;
  bool selftest = false, help = false;
};
// parseArgs：扫描 argv；--help 立即返回；--proxy-user/--proxy-pass、未知选项与缺值均抛 E_ARG(1)。
Options parseArgs(int argc, char** argv) {
  Options o;
  for (int i = 1; i < argc; ++i) {
    std::string a(argv[i]);
    // need：取下一个参数值；缺失即抛 E_ARG，错误文本不复述后续参数值
    auto need = [&](const char* name) -> std::string {
      if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
      return argv[++i];
    };
    if (a == "--help") { o.help = true; return o; }
    else if (a == "--selftest") o.selftest = true;
    else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
    else if (a == "--socks-host") { o.socksHost = need("--socks-host"); o.hasSocksHost = true; }
    else if (a == "--socks-port") { o.socksPortText = need("--socks-port"); o.hasSocksPort = true; }
    else if (a == "--log-level") { o.logLevel = need("--log-level"); o.hasLogLevel = true; }
    // 凭据禁止出现在命令行（进程列表/Sysmon 1 CommandLine 可见），显式拒绝
    else if (a == "--proxy-user" || a == "--proxy-pass")
      throw CardError(1, "E_ARG", "proxy credentials must come from CSKF_PROXY_USER/CSKF_PROXY_PASS env, not CLI");
    else throw CardError(1, "E_ARG", "unknown argument: " + a);
  }
  return o;
}
// usage：打印选项、凭据环境变量与协议范围；不读配置、不初始化 Winsock。
void usage() {
  std::printf("Embedded SOCKS5 proxy for isolated lab (R-C2X-137, loopback only)\n"
              "  --config <file>         JSON config (D02: CLI > env > JSON > macro)\n"
              "  --socks-host <ip>       loopback listen IP literal (127.0.0.0/8 or ::1, default 127.0.0.1)\n"
              "  --socks-port <1..65535> listen port (default 1080)\n"
              "  --log-level <L>         DEBUG|INFO|WARN|ERROR (default INFO)\n"
              "  --selftest              pure in-memory helper assertions; no socket I/O\n"
              "  --help                  print this message\n"
              "Credentials: set CSKF_PROXY_USER and CSKF_PROXY_PASS together for RFC 1929 (05 02);\n"
              "             leave both empty for no-auth (05 00). BIND/UDP ASSOCIATE are rejected (REP 07).\n");
}
// toWideAnsi：把 ANSI 代码页路径转为 UTF-16 供 _wfopen_s 使用；空串或转换失败返回空串。
std::wstring toWideAnsi(const char* s) {
  if (!s || !*s) return {};
  int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
  if (n <= 0) return {};
  std::wstring w(static_cast<size_t>(n), L'\0');
  MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
  w.resize(static_cast<size_t>(n - 1));
  return w;
}
```
条件：见卡头前提；`--help` 在初始化 Winsock 前直接返回，不读取配置；其余选项在四层合并前进入 `Options`，命令行数字词法错误归 `E_ARG`。
检测/噪声：参数解析只读 argv 与栈内存，不写目标、不联网；`--help` 打印用法后退出 0，非法参数抛 `CardError(1,"E_ARG")` 并在 `main` 记 `fatal`。

### 4. UTF-8 校验与严格 JSON 对象解析

本段提供 `validUtf8`（按 RFC 3629 拒绝截断、非法续字节、过长编码、越界码点与代理项）与 `MiniJson`：单遍递归下降解析顶层对象，拒绝重复键、尾随内容、超过 32 层嵌套与非法数字词法；只提取 `socks_host`、`socks_port`、`log_level` 与 `proxy_user`/`proxy_pass` 的空/非空状态，其余字段仅做语法校验并记录键名供未知键告警。类型不符置 `badType`（归 `E_VERIFY`），JSON 中出现非空凭据置 `nonEmptyCred`（归 `E_ARG`）。

```cpp
// 内嵌SOCKS5代理.cpp 第 4/13 段：UTF-8 校验与严格 JSON 对象解析
// validUtf8：按 RFC 3629 校验字节串；拒绝截断、非法续字节、过长编码、超 U+10FFFF 与代理项。
bool validUtf8(const std::string& s) {
  size_t i = 0; while (i < s.size()) { unsigned char c = static_cast<unsigned char>(s[i]);
    if (c < 0x80) { ++i; continue; }
    // 由首字节高位确定 2/3/4 字节序列长度
    size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
    if (!n || i + n > s.size()) return false;
    unsigned int cp = c & (0x7F >> n);
    for (size_t k = 1; k < n; ++k) {
      unsigned char d = static_cast<unsigned char>(s[i + k]);
      // 续字节必须形如 10xxxxxx
      if ((d & 0xC0) != 0x80) return false;
      cp = (cp << 6) | (d & 0x3F);
    }
    // 拒绝过长编码、越界码点与 UTF-16 代理区
    if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
    i += n;
  }
  return true;
}
// MiniJson：RFC 8259 子集单遍解析器；拒绝重复键、尾随内容与超 32 层嵌套，记录顶层键名。
// badType/nonEmptyCred 分别供上层归 E_VERIFY/E_ARG；parse 前调用方已检查 BOM 与 UTF-8。
struct MiniJson {
  const std::string& s; size_t p = 0; int depth = 0; bool topIsObject = false, badType = false, nonEmptyCred = false;
  bool hasHost = false, hasPort = false, hasLevel = false; std::string host, level; uint64_t port = 0; std::vector<std::string> topKeys;
  explicit MiniJson(const std::string& t) : s(t) {}
  // ws：跳过 JSON 允许的空格、制表、回车与换行
  void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
  // hex4：读 4 位十六进制码元，非法或不足返回 false
  bool hex4(unsigned int& out) {
    if (p + 4 > s.size()) return false;
    out = 0; for (int k = 0; k < 4; ++k, ++p) {
      char c = s[p]; // 单个十六进制字符
      int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
      if (d < 0) return false;
      out = (out << 4) | static_cast<unsigned int>(d);
    }
    return true;
  }
  // appendUtf8：码点按 1–4 字节 UTF-8 编码追加到输出（码点解析时已排除代理项）
  static void appendUtf8(std::string& o, unsigned int cp) {
    unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
    for (unsigned int k = 1; k < n; ++k) o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F)); // 其余续字节 10xxxxxx
    o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
  }
  // parseString：解析双引号字符串并处理转义与代理对；未闭合、控制字符或非法转义返回 false
  bool parseString(std::string& out) {
    if (p >= s.size() || s[p++] != '"') return false; out.clear(); while (p < s.size()) {
      unsigned char c = static_cast<unsigned char>(s[p++]);
      if (c == '"') return true; if (c < 0x20) return false; if (c != '\\') { out += static_cast<char>(c); continue; } // 引号结束；控制字符非法；普通字符直接追加
      if (p >= s.size()) return false;
      char e = s[p++];
      if (e == '"' || e == '\\' || e == '/') { out += e; continue; } if (e == 'b') { out += '\b'; continue; } if (e == 'f') { out += '\f'; continue; } // 常见转义
      if (e == 'n') { out += '\n'; continue; } if (e == 'r') { out += '\r'; continue; } if (e == 't') { out += '\t'; continue; }
      if (e != 'u') return false;
      unsigned int cp = 0; if (!hex4(cp)) return false;
      // 高位代理必须紧跟低位代理，孤立代理拒绝
      if (cp >= 0xD800 && cp <= 0xDBFF) {
        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
        p += 2; unsigned int lo = 0;
        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
      } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
      appendUtf8(out, cp);
    }
    return false;
  }
  // parseNumber：按 RFC 8259 校验数字词法并回传原始 token；禁止前导零，交由调用方判整数形式
  bool parseNumber(std::string& tok) {
    size_t start = p; if (p < s.size() && s[p] == '-') ++p; // 记录 token 起点并吞掉负号
    if (p < s.size() && s[p] == '0') ++p;
    else { if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false; while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p; }
    if (p < s.size() && s[p] == '.') { ++p; if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false; while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p; }
    if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
      ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
      if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false; while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
    }
    tok = s.substr(start, p - start); return true;
  }
  // parseMember：按已知键分流；类型不符置 badType 但仍完整解析值，保证语法错误优先归 E_JSON
  bool parseMember(const std::string& key) {
    if (key == "socks_host" || key == "log_level") {
      bool isHost = key == "socks_host"; if (isHost) hasHost = true; else hasLevel = true;
      if (p < s.size() && s[p] == '"') { std::string v; if (!parseString(v)) return false; if (isHost) host = v; else level = v; }
      else { badType = true; if (!parseValue()) return false; } return true;
    }
    if (key == "socks_port") {
      hasPort = true;
      if (p < s.size() && (s[p] == '-' || std::isdigit(static_cast<unsigned char>(s[p])))) {
        std::string tok; if (!parseNumber(tok)) return false;
        // 只接受纯十进制非负整数；负号、小数与指数归类型/格式不符
        bool digitsOnly = !tok.empty(); uint64_t v = 0;
        for (char ch : tok) {
          uint64_t d = ch >= '0' && ch <= '9' ? static_cast<uint64_t>(ch - '0') : 10;
          if (d > 9 || v > (UINT64_MAX - d) / 10) { digitsOnly = false; break; }
          v = v * 10 + d;
        }
        if (digitsOnly) port = v; else badType = true;
      } else { badType = true; if (!parseValue()) return false; }
      return true;
    }
    if (key == "proxy_user" || key == "proxy_pass") {
      if (p < s.size() && s[p] == '"') { std::string v; if (!parseString(v)) return false; if (!v.empty()) nonEmptyCred = true; } // 空串视为未提供，非空凭据禁止落盘
      else { badType = true; if (!parseValue()) return false; } return true;
    }
    return parseValue();
  }
  // parseValue：解析任意 JSON 值并限制嵌套深度；顶层对象把键名记入 topKeys 供未知键告警
  bool parseValue() {
    if (++depth > 32) return false;
    ws(); bool ok = false;
    if (p < s.size()) { char c = s[p];
      if (c == '{') {
        if (depth == 1) topIsObject = true; ++p; ws(); ok = true; std::vector<std::string> keys;
        if (p < s.size() && s[p] == '}') ++p;
        else for (;;) {
          std::string key; ws();
          // 重复键按 E_JSON 拒绝
          if (!parseString(key) || std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
          keys.push_back(key); if (depth == 1) topKeys.push_back(key);
          ws(); if (p >= s.size() || s[p++] != ':') { ok = false; break; }
          ws(); if (!parseMember(key)) { ok = false; break; }
          ws(); if (p >= s.size()) { ok = false; break; }
          if (s[p] == ',') { ++p; continue; } if (s[p] == '}') { ++p; break; }
          ok = false; break;
        }
      } else if (c == '[') {
        ++p; ws(); ok = true;
        if (p < s.size() && s[p] == ']') ++p;
        else for (;;) {
          if (!parseValue()) { ok = false; break; }
          ws(); if (p >= s.size()) { ok = false; break; }
          if (s[p] == ',') { ++p; continue; } if (s[p] == ']') { ++p; break; }
          ok = false; break;
        }
      } else if (c == '"') { std::string t; ok = parseString(t); }
      else if (c == 't') { ok = s.compare(p, 4, "true") == 0; if (ok) p += 4; } else if (c == 'f') { ok = s.compare(p, 5, "false") == 0; if (ok) p += 5; }
      else if (c == 'n') { ok = s.compare(p, 4, "null") == 0; if (ok) p += 4; } else { std::string t; ok = parseNumber(t); }
    }
    --depth; return ok;
  }
  // parse：顶层必须是对象，解析结束后游标须停在文本末尾（拒绝尾随内容）
  bool parse() {
    ws(); if (p >= s.size() || s[p] != '{') return false; bool ok = parseValue(); ws(); return ok && p == s.size();
  }
};
```
条件：见卡头前提；输入文本已由 `loadConfig` 限制在 1 MiB 内并排除 BOM；`MiniJson` 持有文本引用，解析期间文本必须保持有效。
检测/噪声：无独立行为，随主流程（配置加载）触发；纯内存解析，不产生文件、进程或网络事件。

### 5. 配置读取、四层合并、回环监听校验与环境凭据注入

本段实现 `loadConfig`：按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 编译宏` 合并 `socks_host`、`socks_port`、`log_level`，`parseLoopbackHost` 只接受回环 IP 字面量并拒绝 `0.0.0.0`、主机名与私网地址；`<PROXY_USER>`/`<PROXY_PASS>` 仅从环境变量读取，两者皆空进入无认证模式，只设一项、超 255 字节或 JSON 中出现非空凭据均退出 1。最后设置日志阈值并输出不泄密的 `config.loaded` 摘要。

```cpp
// 内嵌SOCKS5代理.cpp 第 5/13 段：配置读取、四层合并、回环监听校验与环境凭据注入
// parseLoopbackHost：只接受回环 IP 字面量（127.0.0.0/8 或 ::1），拒绝 0.0.0.0、主机名与私网地址；
// 成功时把地址族与不含端口的 sockaddr 写入 out，返回 true；调用前须已 WSAStartup。
bool parseLoopbackHost(const std::string& host, sockaddr_storage& out, int& outLen, int& family) {
  in_addr a4{};
  if (inet_pton(AF_INET, host.c_str(), &a4) == 1) {
    const uint8_t* b = reinterpret_cast<const uint8_t*>(&a4.s_addr);
    // 只接受 127.0.0.0/8 回环段；其他 IPv4（含 0.0.0.0 与私网）一律拒绝
    if (b[0] != 127) return false;
    sockaddr_in* s4 = reinterpret_cast<sockaddr_in*>(&out);
    std::memset(s4, 0, sizeof(*s4));
    s4->sin_family = AF_INET; s4->sin_addr = a4;
    outLen = sizeof(sockaddr_in); family = AF_INET; return true;
  }
  in6_addr a6{};
  if (inet_pton(AF_INET6, host.c_str(), &a6) == 1) {
    // 仅接受 ::1：前 15 字节为 0 且末字节为 1
    for (int i = 0; i < 15; ++i) if (a6.s6_addr[i] != 0) return false;
    if (a6.s6_addr[15] != 1) return false;
    sockaddr_in6* s6 = reinterpret_cast<sockaddr_in6*>(&out);
    std::memset(s6, 0, sizeof(*s6));
    s6->sin6_family = AF_INET6; s6->sin6_addr = a6;
    outLen = sizeof(sockaddr_in6); family = AF_INET6; return true;
  }
  return false;
}
// readFileLimited：读配置到 text 并限制 1 MiB；显式路径缺失 E_ARG、权限拒绝 E_PERM、默认缺失记 WARN 返回 false。
bool readFileLimited(const std::wstring& path, std::string& text, bool explicitPath) {
  FILE* fp = nullptr;
  errno_t err = _wfopen_s(&fp, path.c_str(), L"rb");
  if (err != 0 || !fp) {
    if (err == EACCES) throw CardError(4, "E_PERM", "config read denied");
    if (err == ENOENT || err == ENOTDIR) {
      if (explicitPath) throw CardError(1, "E_ARG", "explicit config not found");
      emitLog(2, "WARN", "config.default_missing", 0, "default config missing; skipped");
      return false;
    }
    throw CardError(2, "E_INTERNAL", "config open failed");
  }
  char buf[4096]; size_t got = 0;
  // 分块读取并在累加时立刻检查上限，避免超大文件一次进内存
  while ((got = std::fread(buf, 1, sizeof(buf), fp)) > 0) {
    text.append(buf, got);
    if (text.size() > kMaxConfigBytes) { std::fclose(fp); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
  }
  bool readErr = std::ferror(fp) != 0;
  std::fclose(fp);
  if (readErr) throw CardError(2, "E_INTERNAL", "config read failed");
  return true;
}
// isKnownJsonKey：已知配置键白名单；proxy_user/proxy_pass 只允许为空串。
bool isKnownJsonKey(const std::string& k) {
  return k == "socks_host" || k == "socks_port" || k == "log_level" ||
         k == "proxy_user" || k == "proxy_pass";
}
// loadConfig：按 D02 四层优先级合并并校验；凭据只能来自环境变量，不回显、不落盘。
// 失败分支：显式配置缺失、端口越界、主机非回环、凭据不成对、非空 JSON 凭据、枚举非法归 E_ARG(1)；
// JSON 语法或编码归 E_JSON(3)；字段类型或环境数字词法归 E_VERIFY(3)；读取被拒 E_PERM(4)。
Config loadConfig(const Options& o) {
  // 1) 配置入口：--config > CSKF_CONFIG > 默认 ./cskf.json；显式来源决定缺失是否报错
  const char* envCfg = std::getenv("CSKF_CONFIG");
  bool explicitPath = o.explicitConfig || (envCfg && *envCfg);
  std::string cfgPath = o.configPath;
  if (cfgPath.empty() && envCfg && *envCfg) cfgPath = envCfg;
  if (cfgPath.empty()) cfgPath = CSKF_CONFIG_DEFAULT;
  std::string text;
  bool jsonLoaded = readFileLimited(toWideAnsi(cfgPath.c_str()), text, explicitPath);
  MiniJson mj(text);
  if (jsonLoaded) {
    // BOM、非法 UTF-8、空文件、语法错误、非对象与重复键统一归 E_JSON(3)
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
      throw CardError(3, "E_JSON", "config has UTF-8 BOM");
    if (!validUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
    if (text.find_first_not_of(" \t\r\n") == std::string::npos)
      throw CardError(3, "E_JSON", "config is empty");
    if (!mj.parse() || !mj.topIsObject) throw CardError(3, "E_JSON", "config must be a single JSON object");
    if (mj.badType) throw CardError(3, "E_VERIFY", "JSON field type mismatch");
    if (mj.nonEmptyCred) throw CardError(1, "E_ARG", "non-empty proxy credentials in JSON forbidden; use env");
  }
  Config cfg;
  // 2) socks_host：CLI > CSKF_SOCKS_HOST > JSON socks_host > 编译宏
  const char* envHost = std::getenv("CSKF_SOCKS_HOST");
  if (o.hasSocksHost) cfg.socksHost = o.socksHost;
  else if (envHost && *envHost) cfg.socksHost = envHost;
  else if (jsonLoaded && mj.hasHost) cfg.socksHost = mj.host;
  // 3) socks_port：CLI 词法错 E_ARG、环境词法错 E_VERIFY，最终范围检查归 E_ARG
  const char* envPort = std::getenv("CSKF_SOCKS_PORT");
  uint64_t portVal = CSKF_SOCKS_PORT_DEFAULT;
  if (o.hasSocksPort) {
    if (!parseU64(o.socksPortText.c_str(), portVal))
      throw CardError(1, "E_ARG", "--socks-port must be decimal integer");
  } else if (envPort && *envPort) {
    if (!parseU64(envPort, portVal))
      throw CardError(3, "E_VERIFY", "CSKF_SOCKS_PORT must be decimal integer");
  } else if (jsonLoaded && mj.hasPort) {
    portVal = mj.port;
  }
  if (portVal < 1 || portVal > 65535) throw CardError(1, "E_ARG", "socks_port out of range 1..65535");
  cfg.socksPort = static_cast<uint16_t>(portVal);
  // 4) log_level 合并并校验枚举，随后生效日志阈值
  const char* envLevel = std::getenv("CSKF_LOG_LEVEL");
  if (o.hasLogLevel) cfg.logLevel = o.logLevel;
  else if (envLevel && *envLevel) cfg.logLevel = envLevel;
  else if (jsonLoaded && mj.hasLevel) cfg.logLevel = mj.level;
  if (levelOf(cfg.logLevel.c_str()) < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
  g_logLevel = levelOf(cfg.logLevel.c_str());
  // 5) 监听地址只允许回环字面量，避免启动时为监听地址触发 DNS 或绑定非回环网卡
  sockaddr_storage ss{}; int slen = 0, family = 0;
  if (!parseLoopbackHost(cfg.socksHost, ss, slen, family))
    throw CardError(1, "E_ARG", "socks_host must be loopback IP literal (127.0.0.0/8 or ::1)");
  (void)slen; (void)family; // 供 openListener 再次解析，本层只做校验
  // 6) 凭据只从环境变量读取：两者皆空进入无认证；只设一项或超 255 字节拒绝启动
  const char* envUser = std::getenv("CSKF_PROXY_USER");
  const char* envPass = std::getenv("CSKF_PROXY_PASS");
  cfg.user = envUser ? envUser : "";
  cfg.pass = envPass ? envPass : "";
  if (cfg.user.empty() != cfg.pass.empty())
    throw CardError(1, "E_ARG", "CSKF_PROXY_USER and CSKF_PROXY_PASS must be set together");
  if (!cfg.user.empty()) {
    if (cfg.user.size() > 255 || cfg.pass.size() > 255)
      throw CardError(1, "E_ARG", "proxy credentials must be 1..255 bytes");
    cfg.authRequired = true;
  }
  // 7) 未知 JSON 键只记数量不记值；摘要只含地址、方法码、脱敏凭据标记与日志级别
  if (jsonLoaded) {
    int unknown = 0;
    for (const std::string& k : mj.topKeys) if (!isKnownJsonKey(k)) ++unknown;
    if (unknown > 0)
      emitLog(2, "WARN", "config.unknown", 0, "ignored unknown JSON keys count=" + std::to_string(unknown));
  }
  cfg.jsonLoaded = jsonLoaded;
  emitLog(1, "INFO", "config.loaded", 0,
          "config loaded: listen=" + cfg.socksHost + ":" + std::to_string(cfg.socksPort) +
          " method=" + (cfg.authRequired ? "0x02" : "0x00") +
          " creds=" + (cfg.authRequired ? "env:***" : "none") +
          " log_level=" + cfg.logLevel + " json_loaded=" + (jsonLoaded ? "true" : "false"));
  return cfg;
}
```
条件：见卡头前提；本段需在 `WSAStartup(2.2)` 成功后调用（`inet_pton` 依赖 Winsock 初始化）；凭据环境变量只在当前 shell 临时设置，不回显、不写入用户级/系统级环境变量。
检测/噪声：配置加载读取一个可选 JSON 文件并在 `stderr` 输出 `config.loaded`（及可选 WARN）；不打开监听端口、不发起网络连接；`config.unknown` 只含数量，不输出键名或值。

### 6. 协议纯函数：应答帧、REP 映射、请求头分类、域名与凭据比较

本段集中定义不依赖套接字的协议原语，供状态机与 `--selftest` 共用：`buildReply` 按 RFC 1928 编码 `VER REP RSV ATYP BND.ADDR BND.PORT`（IPv4 10 字节、IPv6 22 字节、失败默认 10 字节）；`mapConnectError` 把 Winsock 连接错误映射到清单行要求的 `REP` 集合；`classifyRequestHeader` 判定 `VER/CMD/ATYP` 并给出直接关闭、回 `REP` 或继续解析；`chooseMethod`、`validDomainName`、`authCheck` 分别处理方法选择、域名语法与凭据比较。

```cpp
// 内嵌SOCKS5代理.cpp 第 6/13 段：SOCKS5 应答帧、REP 映射、方法选择、请求头分类与凭据比较
// buildReply：生成 VER REP RSV ATYP BND.ADDR BND.PORT 应答帧写入 out 并返回字节数（10 或 22）。
// bound 为空或族未知时回 IPv4 0.0.0.0:0（10 字节）；成功帧的 BND 取自上游 getsockname。
size_t buildReply(uint8_t rep, const sockaddr_storage* bound, uint8_t out[22]) {
  // 固定前缀：VER=0x05、REP、RSV=0x00；默认 ATYP=0x01 与 0.0.0.0:0
  out[0] = kSocksVer; out[1] = rep; out[2] = 0x00; out[3] = kAtypIPv4;
  if (bound && bound->ss_family == AF_INET) {
    const sockaddr_in* v4 = reinterpret_cast<const sockaddr_in*>(bound);
    std::memcpy(out + 4, &v4->sin_addr, 4);
    uint16_t port = ntohs(v4->sin_port);
    out[8] = static_cast<uint8_t>(port >> 8); out[9] = static_cast<uint8_t>(port & 0xFF);
    return 10;
  }
  if (bound && bound->ss_family == AF_INET6) {
    // IPv6 绑定地址回 ATYP=0x04 与 16 字节地址，保持帧边界不把 16 字节塞进 ATYP=1
    const sockaddr_in6* v6 = reinterpret_cast<const sockaddr_in6*>(bound);
    out[3] = kAtypIPv6;
    std::memcpy(out + 4, &v6->sin6_addr, 16);
    uint16_t port = ntohs(v6->sin6_port);
    out[20] = static_cast<uint8_t>(port >> 8); out[21] = static_cast<uint8_t>(port & 0xFF);
    return 22;
  }
  std::memset(out + 4, 0, 6);
  return 10;
}
// repName：REP 字节转固定文本，仅用于日志说明。
const char* repName(uint8_t rep) {
  switch (rep) {
    case kRepOk: return "succeeded";
    case kRepGeneralFail: return "general failure";
    case kRepNetUnreach: return "network unreachable";
    case kRepHostUnreach: return "host unreachable";
    case kRepRefused: return "connection refused";
    case kRepCmdNotSupported: return "command not supported";
    case kRepAtypNotSupported: return "address type not supported";
    default: return "unknown REP";
  }
}
// ConnectErrorMap：Winsock 连接错误到 REP 与 D02 短码的映射结果。
struct ConnectErrorMap { uint8_t rep; const char* code; const char* detail; };
// mapConnectError：映射清单行规定的 REP 集合（00/01/03/04/05/07/08）；
// 超时在本卡集合内归入 04 主机不可达并保留短码 E_TIMEOUT，RFC 0x06 不使用。
ConnectErrorMap mapConnectError(int e) {
  switch (e) {
    case WSAECONNREFUSED: return {kRepRefused, "E_NET", "connection refused"};
    case WSAENETUNREACH: return {kRepNetUnreach, "E_NET", "network unreachable"};
    case WSAENETDOWN: return {kRepNetUnreach, "E_NET", "network is down"};
    case WSAEHOSTUNREACH: return {kRepHostUnreach, "E_NET", "host unreachable"};
    case WSAEHOSTDOWN: return {kRepHostUnreach, "E_NET", "host is down"};
    case WSAETIMEDOUT: return {kRepHostUnreach, "E_TIMEOUT", "connect timed out"};
    default: return {kRepGeneralFail, "E_NET", "general upstream failure"};
  }
}
// ReqAction：请求头分类；kParseAddr 继续读地址，kRejectClose 直接关，kRejectReply 回 rep 后关。
enum class ReqAction { kParseAddr, kRejectClose, kRejectReply };
// classifyRequestHeader：校验 VER=5、CMD=1；CMD=2 BIND / CMD=3 UDP ASSOCIATE 回 07，未知 ATYP 回 08。
ReqAction classifyRequestHeader(uint8_t ver, uint8_t cmd, uint8_t rsv, uint8_t atyp, uint8_t& rep) {
  (void)rsv; // RFC 1928 规定 RSV 保留字节由服务端忽略
  if (ver != kSocksVer) return ReqAction::kRejectClose;
  if (cmd != kCmdConnect) { rep = kRepCmdNotSupported; return ReqAction::kRejectReply; }
  if (atyp != kAtypIPv4 && atyp != kAtypDomain && atyp != kAtypIPv6) {
    rep = kRepAtypNotSupported; return ReqAction::kRejectReply;
  }
  return ReqAction::kParseAddr;
}
// chooseMethod：按服务模式从客户端方法列表选唯一允许方法；认证模式只选 0x02，无认证只选 0x00。
bool chooseMethod(const uint8_t* methods, size_t n, bool authRequired, uint8_t& selected) {
  uint8_t want = authRequired ? kMethodUserPass : kMethodNoAuth;
  for (size_t i = 0; i < n; ++i) {
    if (methods[i] == want) { selected = want; return true; }
  }
  return false;
}
// validDomainName：校验 ATYP=0x03 ASCII 域名；1–253 字符，标签 1–63，仅字母数字连字符且首尾非连字符。
bool validDomainName(const uint8_t* s, size_t n) {
  if (n < 1 || n > 253) return false;
  size_t labelLen = 0;
  for (size_t i = 0; i < n; ++i) {
    char c = static_cast<char>(s[i]);
    if (c == '.') {
      // 空标签（连续点或首/尾点）与超长标签都拒绝
      if (labelLen == 0 || labelLen > 63) return false;
      labelLen = 0; continue;
    }
    if (c == '-') {
      // 连字符不能作为标签首或尾字符
      if (labelLen == 0 || i + 1 == n || s[i + 1] == '.') return false;
    } else if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9'))) {
      return false;
    }
    if (++labelLen > 63) return false;
  }
  return labelLen > 0;
}
// authCheck：用户名与口令都以常量时间方式比较（两次都比较后按位与合并），任一不符返回 false。
bool authCheck(const uint8_t* u, size_t ulen, const std::string& cfgUser,
               const uint8_t* p, size_t plen, const std::string& cfgPass) {
  bool okUser = constantTimeEquals(reinterpret_cast<const char*>(u), ulen, cfgUser);
  bool okPass = constantTimeEquals(reinterpret_cast<const char*>(p), plen, cfgPass);
  return okUser & okPass;
}
```
条件：见卡头前提；本段只做内存计算，不创建套接字、不解析 DNS；`mapConnectError` 的 `REP` 集合严格取清单行列出的 `00/01/03/04/05/07/08`。
检测/噪声：无独立行为，随主流程（握手、请求解析、非阻塞连接收尾与自检）触发；无系统调用，不产生事件或网络流量。

### 7. 连接槽管理、单连接清理、非阻塞设置、小帧全量写与监听套接字

本段提供连接表生命周期与监听入口：`allocSlot` 找空闲槽位，`setNonBlocking` 设 `FIONBIO`，`sendAll` 对短应答帧循环写满（遇 `WSAEWOULDBLOCK` 短暂等待可写），`closeConnection` 统一关闭两端套接字、清零凭据暂存、写 `session.done` 后重置槽位，`openListener` 在回环地址上 `socket → bind → listen` 并区分权限错误与端口占用。

```cpp
// 内嵌SOCKS5代理.cpp 第 7/13 段：连接槽管理、单连接清理、非阻塞设置、小帧全量写与监听套接字
// allocSlot：返回第一个空闲槽位下标；64 个槽位全占用时返回 -1，由 accept 分支关闭新连接。
int allocSlot() {
  for (int i = 0; i < kMaxConns; ++i) if (!g_conns[i].used) return i;
  return -1;
}
// setNonBlocking：把套接字设为非阻塞（FIONBIO=1），用于 select 驱动与握手超时控制；失败由后续调用暴露。
void setNonBlocking(SOCKET s) {
  u_long on = 1;
  ioctlsocket(s, FIONBIO, &on);
}
// sendAll：对短帧（握手应答/REP 帧）循环写满；遇 WSAEWOULDBLOCK 用 100 ms select 重试，2 s 未完成返回 false。
bool sendAll(SOCKET s, const uint8_t* data, size_t n) {
  size_t off = 0;
  uint64_t startTick = nowMs();
  while (off < n) {
    int sent = send(s, reinterpret_cast<const char*>(data + off), static_cast<int>(n - off), 0);
    if (sent > 0) { off += static_cast<size_t>(sent); continue; }
    int e = WSAGetLastError();
    if (e == WSAEWOULDBLOCK) {
      if (nowMs() - startTick > 2000) return false;
      // 非阻塞短写未就绪：等待最多 100 ms 可写后重试
      fd_set wf; FD_ZERO(&wf); FD_SET(s, &wf);
      timeval tv{0, 100000};
      select(0, nullptr, &wf, nullptr, &tv);
      continue;
    }
    return false;
  }
  return true;
}
// closeConnection：结束单连接并释放槽位；关闭两端套接字、清零临时凭据、输出 session.done 后重置上下文。
// 输入 reason 写 msg；logRc 为 0 记 INFO，否则 WARN 并写 err（shortCode + detail）；日志字段先快照再重置。
void closeConnection(Conn& c, const char* reason, int logRc, const char* shortCode, const std::string& detail) {
  uint64_t up = c.bytesUp, down = c.bytesDown;
  uint64_t now = nowMs();
  uint64_t dur = now > c.startTick ? now - c.startTick : 0;
  std::string errText;
  // 成功路径 detail 为空不输出 err；失败路径拼「短码: 原因」
  if (!detail.empty()) errText = std::string(shortCode) + ": " + detail;
  if (c.client != INVALID_SOCKET) { closesocket(c.client); c.client = INVALID_SOCKET; }
  if (c.upstream != INVALID_SOCKET) { closesocket(c.upstream); c.upstream = INVALID_SOCKET; }
  // 清零认证暂存与输入缓冲，减少凭据与握手字节在槽位内存中的滞留
  SecureZeroMemory(c.userBuf, sizeof(c.userBuf));
  SecureZeroMemory(c.inBuf, sizeof(c.inBuf));
  std::string msg = "session ended: stream=" + std::to_string(c.streamId) + " reason=" + reason;
  emitLog(logRc == 0 ? 1 : 2, logRc == 0 ? "INFO" : "WARN", "session.done", logRc, msg,
          errText.empty() ? nullptr : errText.c_str(), c.peerAddr,
          static_cast<long long>(up + down), static_cast<long long>(dur));
  // 重置整份上下文并保留槽位下标，供下一次 accept 复用
  int slot = c.slot;
  c = Conn{};
  c.slot = slot;
  c.used = false;
}
// openListener：在配置的回环地址与端口创建监听套接字；socket 失败 E_NET(2)、绑定被拒 E_PERM(4)、
// 端口占用/其他监听失败 E_NET(2)；成功返回监听套接字并设为非阻塞。
SOCKET openListener(const Config& cfg) {
  sockaddr_storage ss{}; int slen = 0, family = 0;
  if (!parseLoopbackHost(cfg.socksHost, ss, slen, family))
    throw CardError(1, "E_ARG", "socks_host is not a loopback IP literal");
  // 回填网络字节序端口
  if (family == AF_INET) reinterpret_cast<sockaddr_in*>(&ss)->sin_port = htons(cfg.socksPort);
  else reinterpret_cast<sockaddr_in6*>(&ss)->sin6_port = htons(cfg.socksPort);
  SOCKET s = socket(family, SOCK_STREAM, IPPROTO_TCP);
  if (s == INVALID_SOCKET)
    throw CardError(2, "E_NET", std::string("socket failed: ") + wsaErrName(WSAGetLastError()));
  setNonBlocking(s);
  if (bind(s, reinterpret_cast<const sockaddr*>(&ss), slen) == SOCKET_ERROR) {
    int e = WSAGetLastError();
    closesocket(s);
    // 权限不足单独归 E_PERM(4)；端口占用等归 E_NET(2)
    if (e == WSAEACCES) throw CardError(4, "E_PERM", "bind denied: WSAEACCES");
    throw CardError(2, "E_NET", std::string("bind failed: ") + wsaErrName(e));
  }
  if (listen(s, SOMAXCONN) == SOCKET_ERROR) {
    int e = WSAGetLastError();
    closesocket(s);
    throw CardError(2, "E_NET", std::string("listen failed: ") + wsaErrName(e));
  }
  return s;
}
```
条件：见卡头前提；`openListener` 仅在 `loadConfig` 通过后调用；`sendAll` 只用于 ≤22 字节的 SOCKS 应答帧，不用于大批量转发数据。
检测/噪声：`socket/bind/listen` 在主机创建回环 TCP 监听项（`127.0.0.1:<SOCKS_PORT>`，状态 `LISTEN`），不产生出站连接；`closeConnection` 关闭该会话的客户端与上游套接字并释放槽位，`session.done` 为程序自产日志。

### 8. 握手状态机：问候、方法协商与 RFC 1929 子协商

本段实现握手阶段：`stateNeedsBytes` 给出各状态需要读满的字节数，`isGreetingOrAuth`/`isRequestState` 供事件循环分流；`processGreetingStage` 校验 `VER=5`、`NMETHODS≥1` 并由 `chooseMethod` 决定回 `05 00` 或 `05 02`，无可接受方法回 `05 FF` 并关闭；`processAuthStage` 按 `01 ULEN UNAME PLEN PASS` 读取并做常量时间比较，回 `01 00` 或 `01 01`；`advanceHandshake` 在客户端可读时循环读满当前阶段并驱动状态迁移。

```cpp
// 内嵌SOCKS5代理.cpp 第 8/13 段：握手、方法协商与 RFC 1929 用户名口令子协商
// isGreetingOrAuth：判断状态是否属于问候或认证阶段（这部分只读客户端，不涉及上游）。
bool isGreetingOrAuth(State s) {
  return s == State::kGreetingHeader || s == State::kGreetingMethods || s == State::kAuthHeader || s == State::kAuthUname || s == State::kAuthPlen || s == State::kAuthPass;
}
// isRequestState：判断状态是否属于请求解析阶段（请求头、地址、端口）。
bool isRequestState(State s) {
  return s == State::kReqHeader || s == State::kReqAddr || s == State::kReqPort;
}
// stateNeedsBytes：返回当前阶段还需读取的字节数；0 表示不在读取阶段（kConnecting/kRelay）。
// 域名地址分两轮：aux==0 时先读 1 字节长度，随后 aux 已置为长度，再读 aux 字节名字。
size_t stateNeedsBytes(const Conn& c) {
  switch (c.state) {
    case State::kGreetingHeader: return 2;
    case State::kGreetingMethods: return c.aux;
    case State::kAuthHeader: return 2;
    case State::kAuthUname: return c.aux;
    case State::kAuthPlen: return 1;
    case State::kAuthPass: return c.aux;
    case State::kReqHeader: return 4;
    case State::kReqAddr:
      if (c.atyp == kAtypIPv4) return 4;
      if (c.atyp == kAtypIPv6) return 16;
      return c.aux == 0 ? 1 : c.aux;
    case State::kReqPort: return 2;
    default: return 0;
  }
}
// processGreetingStage：处理 VER/NMETHODS 与方法列表；成功后转入 kAuthHeader 或 kReqHeader，失败关闭连接。
// 失败分支：VER!=5 或 NMETHODS=0 不回正常应答直接关闭；无允许方法回 05 FF 关闭；发送失败按 E_NET 关闭。
bool processGreetingStage(Conn& c, const Config& cfg) {
  if (c.state == State::kGreetingHeader) {
    uint8_t ver = c.inBuf[0], nmethods = c.inBuf[1]; c.inLen = 0;
    // 版本不符不回正常 SOCKS5 应答，直接关闭
    if (ver != kSocksVer) {
      emitLog(2, "WARN", "greeting.failed", 3, "bad greeting version: stream=" + std::to_string(c.streamId), "E_VERSION: greeting VER is not 0x05", c.peerAddr);
      closeConnection(c, "bad greeting version", 3, "E_VERSION", "greeting VER is not 0x05");
      return false;
    }
    // NMETHODS 按 RFC 1928 取 1–255，0 表示客户端未提供任何方法
    if (nmethods == 0) {
      emitLog(2, "WARN", "greeting.failed", 3, "empty method list: stream=" + std::to_string(c.streamId), "E_VERIFY: NMETHODS must be at least 1", c.peerAddr);
      closeConnection(c, "empty method list", 3, "E_VERIFY", "NMETHODS must be at least 1");
      return false;
    }
    c.aux = nmethods; c.state = State::kGreetingMethods; return true;
  }
  // kGreetingMethods：按服务模式从方法列表选唯一允许方法
  uint8_t selected = 0; bool ok = chooseMethod(c.inBuf, c.aux, cfg.authRequired, selected);
  c.inLen = 0;
  if (!ok) {
    // 无可接受方法：回 05 FF 并关闭；绝不回退到另一方法
    uint8_t ff[2] = {kSocksVer, kMethodNone}; bool sent = sendAll(c.client, ff, 2);
    emitLog(2, "WARN", "auth.failed", 4, "method negotiation failed: stream=" + std::to_string(c.streamId), sent ? "E_AUTH: client offered no permitted method" : "E_AUTH: no permitted method; 05 FF send failed", c.peerAddr);
    closeConnection(c, "no acceptable method", 4, "E_AUTH", "client offered no permitted method");
    return false;
  }
  uint8_t sel[2] = {kSocksVer, selected}; if (!sendAll(c.client, sel, 2)) {
    closeConnection(c, "method reply failed", 2, "E_NET", "send method selection failed");
    return false;
  }
  // 认证模式进入 RFC 1929 子协商，无认证模式直接进入请求解析
  if (selected == kMethodUserPass) c.state = State::kAuthHeader; else c.state = State::kReqHeader;
  return true;
}
// processAuthStage：处理 RFC 1929 的 01 ULEN UNAME PLEN PASS；成功后转入 kReqHeader，失败回 01 01 并关闭。
// 失败分支：版本/空长度回 01 01（E_VERSION 或 E_AUTH）；用户口令不符回 01 01 并记 auth.failed rc=4。
bool processAuthStage(Conn& c, const Config& cfg) {
  if (c.state == State::kAuthHeader) {
    uint8_t ver = c.inBuf[0], ulen = c.inBuf[1]; c.inLen = 0;
    if (ver != 0x01) { // 子协商版本必须为 0x01
      uint8_t bad[2] = {0x01, 0x01}; sendAll(c.client, bad, 2);
      emitLog(2, "WARN", "auth.failed", 3, "bad auth version: stream=" + std::to_string(c.streamId), "E_VERSION: RFC1929 VER is not 0x01", c.peerAddr);
      closeConnection(c, "bad auth version", 3, "E_VERSION", "RFC1929 VER is not 0x01");
      return false;
    }
    // RFC 1929 ULEN 取 1–255；长度为 0 视为畸形请求
    if (ulen == 0) {
      uint8_t bad[2] = {0x01, 0x01}; sendAll(c.client, bad, 2);
      emitLog(2, "WARN", "auth.failed", 4, "empty username: stream=" + std::to_string(c.streamId), "E_AUTH: RFC1929 ULEN is zero", c.peerAddr);
      closeConnection(c, "empty username", 4, "E_AUTH", "RFC1929 ULEN is zero");
      return false;
    }
    c.aux = ulen; c.state = State::kAuthUname; return true;
  }
  if (c.state == State::kAuthUname) {
    // ULEN 已保证 1–255 且 inBuf 容量 512，拷贝到 userBuf 等待口令读完后一起比较
    std::memcpy(c.userBuf, c.inBuf, c.inLen); c.userLen = c.inLen; c.inLen = 0;
    c.state = State::kAuthPlen; return true;
  }
  if (c.state == State::kAuthPlen) {
    uint8_t plen = c.inBuf[0]; c.inLen = 0;
    if (plen == 0) {
      uint8_t bad[2] = {0x01, 0x01}; sendAll(c.client, bad, 2);
      emitLog(2, "WARN", "auth.failed", 4, "empty password: stream=" + std::to_string(c.streamId), "E_AUTH: RFC1929 PLEN is zero", c.peerAddr);
      closeConnection(c, "empty password", 4, "E_AUTH", "RFC1929 PLEN is zero");
      return false;
    }
    c.aux = plen; c.state = State::kAuthPass; return true;
  }
  // kAuthPass：用户名与口令都读满后做常量时间比较；成功回 01 00，失败回 01 01
  bool ok = authCheck(c.userBuf, c.userLen, cfg.user, c.inBuf, c.aux, cfg.pass);
  SecureZeroMemory(c.userBuf, sizeof(c.userBuf)); c.userLen = 0; c.inLen = 0;
  uint8_t resp[2] = {0x01, static_cast<uint8_t>(ok ? 0x00 : 0x01)}; if (!sendAll(c.client, resp, 2)) {
    closeConnection(c, "auth reply failed", 2, "E_NET", "send auth reply failed");
    return false;
  }
  if (!ok) {
    emitLog(2, "WARN", "auth.failed", 4, "authentication failed: stream=" + std::to_string(c.streamId), "E_AUTH: username or password mismatch", c.peerAddr);
    closeConnection(c, "authentication failed", 4, "E_AUTH", "username or password mismatch");
    return false;
  }
  emitLog(1, "INFO", "auth.ok", 0, "RFC1929 user/pass accepted: stream=" + std::to_string(c.streamId), nullptr, c.peerAddr);
  c.state = State::kReqHeader; return true;
}
// advanceHandshake：客户端可读时循环读满当前阶段；recv 返回 0 或错误按 E_NET 关闭。
// 返回 false 表示连接已关闭；进入请求阶段或等待更多字节返回 true。
bool advanceHandshake(Conn& c, const Config& cfg) {
  while (c.used && isGreetingOrAuth(c.state)) {
    size_t need = stateNeedsBytes(c);
    if (need == 0 || need > sizeof(c.inBuf) || c.inLen > need) {
      closeConnection(c, "invalid handshake state", 3, "E_VERIFY", "handshake state/need mismatch");
      return false;
    }
    if (c.inLen < need) {
      int got = recv(c.client, reinterpret_cast<char*>(c.inBuf) + c.inLen, static_cast<int>(need - c.inLen), 0);
      if (got == 0) {
        closeConnection(c, "peer closed during handshake", 2, "E_NET", "recv returned 0 during handshake");
        return false;
      }
      if (got < 0) { int e = WSAGetLastError(); // 非阻塞套接字暂无更多数据：回到 select 等待
        if (e == WSAEWOULDBLOCK) return true;
        closeConnection(c, "handshake recv failed", 2, "E_NET", std::string("recv failed: ") + wsaErrName(e));
        return false;
      }
      c.inLen += static_cast<size_t>(got);
      if (c.inLen < need) continue;
    }
    // 当前阶段已读满：按状态分发到问候或认证处理函数
    bool isAuth = c.state == State::kAuthHeader || c.state == State::kAuthUname || c.state == State::kAuthPlen || c.state == State::kAuthPass;
    bool cont = isAuth ? processAuthStage(c, cfg) : processGreetingStage(c, cfg); if (!cont) return false;
  }
  return true;
}
```
条件：见卡头前提；`advanceHandshake` 只在 `select` 报告客户端可读时调用，客户端套接字已设为非阻塞；握手与请求共用 `accept` 时设置的 10 s 截止时刻。
检测/噪声：网络流上可见明文 `05 <NMETHODS> <METHODS...>` 与回复 `05 00`/`05 02`/`05 FF`；`05 02` 后紧跟 `01 ULEN UNAME PLEN PASS` 明文子协商与 `01 00`/`01 01`，失败后连接随即 FIN/RST；`greeting.failed`/`auth.failed`/`auth.ok` 为程序自产日志。

### 9. 请求解析：请求头、地址与端口

本段实现 `processRequestStage` 与 `advanceRequest`：请求头经 `classifyRequestHeader` 分类，`CMD=2` BIND、`CMD=3` UDP ASSOCIATE 与任何非 `CONNECT` 命令回 `REP=0x07` 并关闭，未知 `ATYP` 回 `0x08` 并关闭，`VER!=5` 直接关闭；`ATYP=1/4` 读 4/16 字节转数字字符串，`ATYP=3` 分两轮读长度与域名并校验语法（长度 0 或非法回 `0x01`）；端口 2 字节大端读满后检查非 0，再交给第 10 段的 `startConnect`。

```cpp
// 内嵌SOCKS5代理.cpp 第 9/13 段：请求解析（请求头、地址、端口）与拒绝应答
// sendReplyFrame：向客户端发送一条 SOCKS5 应答帧（最多 22 字节）；发送失败按 E_NET 关闭并返回 false。
bool sendReplyFrame(Conn& c, uint8_t rep, const sockaddr_storage* bound) {
  uint8_t frame[22];
  size_t n = buildReply(rep, bound, frame);
  if (sendAll(c.client, frame, n)) return true;
  closeConnection(c, "reply send failed", 2, "E_NET",
                  std::string("send reply failed: ") + wsaErrName(WSAGetLastError()));
  return false;
}
// startConnect 前向声明：实现位于第 10 段；请求端口解析完成后调用，可能立即成功或转入 kConnecting。
bool startConnect(Conn& c);
// processRequestStage：处理 VER CMD RSV ATYP 请求头、ATYP 地址与端口；inBuf 已读满当前阶段。
// 失败分支：VER!=5 直接关闭；CMD!=1 回 07（含 BIND/UDP ASSOCIATE）；未知 ATYP 回 08；长度 0/非法域名/端口 0 回 01。
bool processRequestStage(Conn& c) {
  if (c.state == State::kReqHeader) {
    uint8_t ver = c.inBuf[0], cmd = c.inBuf[1], rsv = c.inBuf[2], atyp = c.inBuf[3];
    c.inLen = 0;
    uint8_t rep = 0;
    ReqAction act = classifyRequestHeader(ver, cmd, rsv, atyp, rep);
    // VER!=5 直接关闭，不回 SOCKS 应答帧
    if (act == ReqAction::kRejectClose) {
      emitLog(2, "WARN", "request.rejected", 3,
              "request rejected: stream=" + std::to_string(c.streamId) + " bad VER",
              "E_VERSION: request VER is not 0x05", c.peerAddr);
      closeConnection(c, "bad request version", 3, "E_VERSION", "request VER is not 0x05");
      return false;
    }
    if (act == ReqAction::kRejectReply) {
      // CMD=2 BIND / CMD=3 UDP ASSOCIATE 及任意非 CONNECT 回 07；未知 ATYP 回 08；不读残余地址字节
      if (!sendReplyFrame(c, rep, nullptr)) return false;
      std::string detail = (rep == kRepCmdNotSupported)
          ? ("command not supported: CMD=0x" + hexByte(cmd))
          : ("address type not supported: ATYP=0x" + hexByte(atyp));
      emitLog(2, "WARN", "request.rejected", 3,
              "request rejected: stream=" + std::to_string(c.streamId) + " CMD=0x" + hexByte(cmd) +
              " ATYP=0x" + hexByte(atyp) + " REP=0x" + hexByte(rep),
              ("E_TYPE: " + detail).c_str(), c.peerAddr);
      closeConnection(c, "request rejected", 3, "E_TYPE", detail);
      return false;
    }
    c.atyp = atyp; c.aux = 0; c.state = State::kReqAddr;
    return true;
  }
  if (c.state == State::kReqAddr) {
    // ATYP=1 IPv4：4 字节地址转数字字符串
    if (c.atyp == kAtypIPv4) {
      inet_ntop(AF_INET, c.inBuf, c.targetHost, sizeof(c.targetHost));
      c.inLen = 0; c.state = State::kReqPort; return true;
    }
    // ATYP=4 IPv6：16 字节地址转数字字符串
    if (c.atyp == kAtypIPv6) {
      inet_ntop(AF_INET6, c.inBuf, c.targetHost, sizeof(c.targetHost));
      c.inLen = 0; c.state = State::kReqPort; return true;
    }
    // ATYP=3 域名：第一轮 1 字节长度，第二轮 aux 字节名字
    if (c.aux == 0) {
      uint8_t len = c.inBuf[0];
      c.inLen = 0;
      if (len == 0) {
        if (!sendReplyFrame(c, kRepGeneralFail, nullptr)) return false;
        emitLog(2, "WARN", "request.rejected", 3,
                "request rejected: stream=" + std::to_string(c.streamId) + " zero-length domain",
                "E_VERIFY: ATYP domain length is zero", c.peerAddr);
        closeConnection(c, "zero-length domain", 3, "E_VERIFY", "ATYP domain length is zero");
        return false;
      }
      c.aux = len; return true;
    }
    if (!validDomainName(c.inBuf, c.aux)) {
      if (!sendReplyFrame(c, kRepGeneralFail, nullptr)) return false;
      emitLog(2, "WARN", "request.rejected", 3,
              "request rejected: stream=" + std::to_string(c.streamId) + " invalid domain syntax",
              "E_VERIFY: invalid ATYP=0x03 domain", c.peerAddr);
      closeConnection(c, "invalid domain", 3, "E_VERIFY", "invalid ATYP=0x03 domain syntax");
      return false;
    }
    std::memcpy(c.targetHost, c.inBuf, c.aux);
    c.targetHost[c.aux] = '\0';
    c.inLen = 0; c.state = State::kReqPort; return true;
  }
  // kReqPort：2 字节大端端口，0 视为非法请求并回 01
  c.targetPort = static_cast<uint16_t>((static_cast<uint16_t>(c.inBuf[0]) << 8) | c.inBuf[1]);
  c.inLen = 0;
  if (c.targetPort == 0) {
    if (!sendReplyFrame(c, kRepGeneralFail, nullptr)) return false;
    emitLog(2, "WARN", "request.rejected", 3,
            "request rejected: stream=" + std::to_string(c.streamId) + " target port 0",
            "E_VERIFY: DST.PORT is zero", c.peerAddr);
    closeConnection(c, "zero target port", 3, "E_VERIFY", "DST.PORT is zero");
    return false;
  }
  // 记录的目标已完整，进入 getaddrinfo + 非阻塞 connect
  return startConnect(c);
}
// advanceRequest：请求阶段可读时循环读满请求头/地址/端口；recv 0 或错误按 E_NET 关闭。
// 返回 false 表示连接已关闭或 connect 立即失败；进入 kConnecting/kRelay 后返回 true。
bool advanceRequest(Conn& c) {
  while (c.used && isRequestState(c.state)) {
    size_t need = stateNeedsBytes(c);
    if (need == 0 || need > sizeof(c.inBuf) || c.inLen > need) {
      closeConnection(c, "invalid request state", 3, "E_VERIFY", "request state/need mismatch");
      return false;
    }
    if (c.inLen < need) {
      int got = recv(c.client, reinterpret_cast<char*>(c.inBuf) + c.inLen, static_cast<int>(need - c.inLen), 0);
      if (got == 0) {
        closeConnection(c, "peer closed during request", 2, "E_NET", "recv returned 0 during request");
        return false;
      }
      if (got < 0) {
        int e = WSAGetLastError();
        // 非阻塞套接字暂无数据：回到 select 等待
        if (e == WSAEWOULDBLOCK) return true;
        closeConnection(c, "request recv failed", 2, "E_NET", std::string("recv failed: ") + wsaErrName(e));
        return false;
      }
      c.inLen += static_cast<size_t>(got);
      if (c.inLen < need) continue;
    }
    if (!processRequestStage(c)) return false;
  }
  return true;
}
```
条件：见卡头前提；`advanceRequest` 只在 `select` 报告客户端可读时调用；域名目标只做语法校验，随后由 `getaddrinfo` 解析，仅用于隔离靶场 `lab.test` 或本机测试服务。
检测/噪声：被拒请求只产生一条入站方向的小应答（`05 07 ...`、`05 08 ...` 或 `05 01 ...`）后立即关闭，不产生出站 TCP SYN；`request.rejected` 为程序自产日志，记录 `CMD`/`ATYP`/`REP` 与 `stream`，不含凭据。

### 10. 非阻塞 connect、SO_ERROR 判定与 REP 收尾

本段实现 `finishConnect`、`startConnect` 与 `handleConnectReady`：按 `ATYP` 限定地址族调用 `getaddrinfo`（失败回 `REP=0x04`），逐个候选 `socket` + 非阻塞 `connect`；`connect` 立即成功或返回 `WSAEWOULDBLOCK`/`WSAEINPROGRESS` 后进入 `kConnecting`，由事件循环在 `select` 写/异常集合就绪时读 `SO_ERROR` 判定。成功时用上游 `getsockname` 填 `BND.ADDR/BND.PORT` 回 `00` 并转入 `kRelay`，失败按 `mapConnectError` 回 `01/03/04/05` 并关闭。

```cpp
// 内嵌SOCKS5代理.cpp 第 10/13 段：getaddrinfo、非阻塞 connect、SO_ERROR 判定与 REP 收尾
// finishConnect：对 connect 结果收尾；ok 为真表示成功或 SO_ERROR=0，error 为失败时的 WSA 错误码。
// 失败分支：回失败帧后关闭；成功分支：回 00 帧并清零转发统计、进入 kRelay；返回 false 表示连接已关闭。
bool finishConnect(Conn& c, bool ok, int error) {
  if (!ok) {
    ConnectErrorMap m = mapConnectError(error);
    std::string err = std::string(m.code) + ": " + m.detail + " (" + wsaErrName(error) + ")";
    // 先记 connect.failed，再回失败帧并关闭该会话
    emitLog(2, "WARN", "connect.failed", 2,
            "upstream connect failed: stream=" + std::to_string(c.streamId) + " target=" + c.targetHost + ":" +
            std::to_string(c.targetPort) + " REP=0x" + hexByte(m.rep) + " (" + repName(m.rep) + ")",
            err.c_str(), c.peerAddr, -1, static_cast<long long>(nowMs() - c.startTick));
    if (!sendReplyFrame(c, m.rep, nullptr)) return false;
    closeConnection(c, "upstream connect failed", 2, m.code,
                    m.detail + " target=" + c.targetHost + ":" + std::to_string(c.targetPort));
    return false;
  }
  // 成功：用上游套接字本地绑定地址构造 BND.ADDR/BND.PORT，客户端不依赖该地址重连
  sockaddr_storage local{}; int llen = static_cast<int>(sizeof(local));
  if (getsockname(c.upstream, reinterpret_cast<sockaddr*>(&local), &llen) == SOCKET_ERROR)
    std::memset(&local, 0, sizeof(local)); // 取不到时回 0.0.0.0:0，不影响转发
  if (!sendReplyFrame(c, kRepOk, &local)) return false;
  // 进入转发状态并清零统计与缓冲；lastActivity 从现在起算
  c.state = State::kRelay;
  c.c2uOff = c.c2uLen = c.u2cOff = c.u2cLen = 0;
  c.bytesUp = c.bytesDown = 0;
  c.clientReadEof = c.upstreamReadEof = false;
  c.clientSendClosed = c.upstreamSendClosed = false;
  c.lastActivity = nowMs();
  emitLog(1, "INFO", "connect.ok", 0,
          "upstream connected: stream=" + std::to_string(c.streamId) + " target=" + c.targetHost + ":" +
          std::to_string(c.targetPort), nullptr, c.peerAddr, -1, static_cast<long long>(nowMs() - c.startTick));
  return true;
}
// startConnect：按请求目标调用 getaddrinfo 并尝试非阻塞 connect；可能立即成功或进入 kConnecting。
// 失败分支：解析失败回 REP=04（E_NET）；全部候选立即失败按末次错误映射 REP；成功返回 true。
bool startConnect(Conn& c) {
  addrinfo hints{};
  // ATYP=1/4 限定地址族，ATYP=3 域名交给系统解析器返回 A/AAAA 候选
  hints.ai_family = c.atyp == kAtypIPv4 ? AF_INET : (c.atyp == kAtypIPv6 ? AF_INET6 : AF_UNSPEC);
  hints.ai_socktype = SOCK_STREAM;
  hints.ai_protocol = IPPROTO_TCP;
  char portText[8];
  std::snprintf(portText, sizeof(portText), "%u", static_cast<unsigned>(c.targetPort));
  addrinfo* res = nullptr;
  int gai = getaddrinfo(c.targetHost, portText, &hints, &res);
  if (gai != 0) {
    // 解析失败统一回 04 主机不可达，err 只记 getaddrinfo 返回码
    emitLog(2, "WARN", "connect.failed", 2,
            "name resolution failed: stream=" + std::to_string(c.streamId) + " target=" + c.targetHost,
            ("E_NET: getaddrinfo error " + std::to_string(gai)).c_str(), c.peerAddr);
    if (!sendReplyFrame(c, kRepHostUnreach, nullptr)) return false;
    closeConnection(c, "name resolution failed", 2, "E_NET", "getaddrinfo failed for " + std::string(c.targetHost));
    return false;
  }
  SOCKET chosen = INVALID_SOCKET;
  int lastErr = 0;
  bool pending = false;
  for (addrinfo* ai = res; ai != nullptr; ai = ai->ai_next) {
    SOCKET s = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
    if (s == INVALID_SOCKET) { lastErr = WSAGetLastError(); continue; }
    setNonBlocking(s);
    int rc = connect(s, ai->ai_addr, static_cast<int>(ai->ai_addrlen));
    if (rc == 0) { chosen = s; pending = false; lastErr = 0; break; }
    int e = WSAGetLastError();
    // 非阻塞 connect 进行中：交给 select 写/异常集合与 SO_ERROR 判定
    if (e == WSAEWOULDBLOCK || e == WSAEINPROGRESS) { chosen = s; pending = true; lastErr = 0; break; }
    // 立即失败：记录错误并尝试下一个候选地址
    lastErr = e; closesocket(s);
  }
  freeaddrinfo(res);
  if (chosen == INVALID_SOCKET) {
    // 全部候选创建/连接立即失败，按最后错误映射 REP（无错误时默认主机不可达）
    int err = lastErr != 0 ? lastErr : WSAEHOSTUNREACH;
    ConnectErrorMap m = mapConnectError(err);
    emitLog(2, "WARN", "connect.failed", 2,
            "upstream connect failed: stream=" + std::to_string(c.streamId) + " target=" + c.targetHost + ":" +
            std::to_string(c.targetPort) + " REP=0x" + hexByte(m.rep),
            (std::string(m.code) + ": " + m.detail + " (" + wsaErrName(err) + ")").c_str(), c.peerAddr);
    if (!sendReplyFrame(c, m.rep, nullptr)) return false;
    closeConnection(c, "upstream connect failed", 2, m.code,
                    std::string(m.detail) + " (" + wsaErrName(err) + ")");
    return false;
  }
  c.upstream = chosen;
  if (!pending) return finishConnect(c, true, 0);
  // 非阻塞 connect 等待完成：记 5 s 截止时刻，由 select 的 write/except 就绪与 SO_ERROR 判定
  c.state = State::kConnecting;
  c.deadline = nowMs() + kConnectTimeoutMs;
  return true;
}
// handleConnectReady：select 报告上游写/异常就绪时读取 SO_ERROR；0 表示连接成功，否则按错误映射 REP。
void handleConnectReady(Conn& c) {
  int soErr = 0; int optLen = static_cast<int>(sizeof(soErr));
  if (getsockopt(c.upstream, SOL_SOCKET, SO_ERROR, reinterpret_cast<char*>(&soErr), &optLen) == SOCKET_ERROR)
    soErr = WSAGetLastError();
  if (soErr == 0) finishConnect(c, true, 0);
  else finishConnect(c, false, soErr);
}
```
条件：见卡头前提；目标解析与连接只在客户端请求到达后发起；域名解析使用运行节点系统解析器，仅用于已授权隔离靶场中的测试域名或测试服务地址。
检测/噪声：解析阶段由**代理进程**向外发起 DNS 查询（中继侧 DNS 服务器/抓包/Sysmon 22 可见），连接阶段由代理进程向目标发起 TCP SYN；成功时回 `05 00 00 <ATYP> <BND>`，失败分别回 `05 05/04/03/01`；`connect.ok`/`connect.failed` 为程序自产日志。

### 11. select 驱动的 8 KiB 双向转发、短写续传与半关闭

本段实现转发泵：`flushOne` 把方向缓冲写给目的端，非阻塞短写保留 `off/len` 待下次续写，其他错误关闭连接；`pumpRelay` 按「读客户端 → 写上游 → 半关闭上游发送 → 读上游 → 写客户端 → 半关闭客户端发送 → 双向结束关闭」顺序驱动。只在一侧 `recv` 返回 0 时置对应读 EOF，等该方向缓冲清空才 `shutdown(SD_SEND)`；两侧都 EOF 且缓冲清空才 `closesocket` 并释放槽位，避免半关闭被整连接关闭截断。

```cpp
// 内嵌SOCKS5代理.cpp 第 11/13 段：8 KiB 双向转发、短写续传与半关闭
// flushOne：把 buf[off..len) 写给 dst；成功推进 off/len 与计数，遇 WSAEWOULDBLOCK 保留余量返回 true；
// 其他发送错误调用 closeConnection（E_NET）并返回 false，调用方须立即停止访问该连接。
bool flushOne(Conn& c, SOCKET dst, uint8_t* buf, size_t& off, size_t& len, uint64_t& counter, const char* side) {
  while (off < len) {
    int sent = send(dst, reinterpret_cast<const char*>(buf + off), static_cast<int>(len - off), 0);
    if (sent > 0) {
      off += static_cast<size_t>(sent);
      counter += static_cast<uint64_t>(sent);
      c.lastActivity = nowMs();
      continue;
    }
    int e = WSAGetLastError();
    // 目的端暂不可写：保留 off/len，下次可写就绪或下次 pump 时续写
    if (e == WSAEWOULDBLOCK) return true;
    closeConnection(c, "relay send failed", 2, "E_NET",
                    std::string(side) + " send failed: " + wsaErrName(e));
    return false;
  }
  // 缓冲写完：复位偏移与长度，允许源端继续读取
  off = 0; len = 0;
  return true;
}
// pumpRelay：单连接一次转发泵；clientReadable/upstreamReadable 来自 select 的读集合。
// 读与写都使用 8 KiB 方向缓冲；任一致命错误或双向完成后关闭连接并立即返回，不再访问 c。
void pumpRelay(Conn& c, bool clientReadable, bool upstreamReadable) {
  // 1) 客户端可读且 c2u 为空时读取；缓冲被写满后不再登记读，形成背压
  if (clientReadable && c.c2uLen == 0) {
    int got = recv(c.client, reinterpret_cast<char*>(c.c2u), static_cast<int>(kRelayBuf), 0);
    if (got > 0) { c.c2uOff = 0; c.c2uLen = static_cast<size_t>(got); c.lastActivity = nowMs(); }
    else if (got == 0) { c.clientReadEof = true; }
    else {
      int e = WSAGetLastError();
      if (e != WSAEWOULDBLOCK) {
        closeConnection(c, "relay recv failed", 2, "E_NET",
                        std::string("client recv failed: ") + wsaErrName(e));
        return;
      }
    }
  }
  // 2) 把 c2u 写给上游；非阻塞短写保留剩余
  if (c.c2uLen > 0) {
    if (!flushOne(c, c.upstream, c.c2u, c.c2uOff, c.c2uLen, c.bytesUp, "upstream")) return;
  }
  // 3) 客户端读侧 EOF 且 c2u 清空：对上游 shutdown(SD_SEND) 半关闭，保留反向流量
  if (c.c2uLen == 0 && c.clientReadEof && !c.upstreamSendClosed) {
    shutdown(c.upstream, SD_SEND);
    c.upstreamSendClosed = true;
  }
  // 4) 上游可读且 u2c 为空时读取
  if (upstreamReadable && c.u2cLen == 0) {
    int got = recv(c.upstream, reinterpret_cast<char*>(c.u2c), static_cast<int>(kRelayBuf), 0);
    if (got > 0) { c.u2cOff = 0; c.u2cLen = static_cast<size_t>(got); c.lastActivity = nowMs(); }
    else if (got == 0) { c.upstreamReadEof = true; }
    else {
      int e = WSAGetLastError();
      if (e != WSAEWOULDBLOCK) {
        closeConnection(c, "relay recv failed", 2, "E_NET",
                        std::string("upstream recv failed: ") + wsaErrName(e));
        return;
      }
    }
  }
  // 5) 把 u2c 写给客户端
  if (c.u2cLen > 0) {
    if (!flushOne(c, c.client, c.u2c, c.u2cOff, c.u2cLen, c.bytesDown, "client")) return;
  }
  // 6) 上游读侧 EOF 且 u2c 清空：对客户端 shutdown(SD_SEND) 半关闭
  if (c.u2cLen == 0 && c.upstreamReadEof && !c.clientSendClosed) {
    shutdown(c.client, SD_SEND);
    c.clientSendClosed = true;
  }
  // 7) 双向读侧均 EOF 且两条缓冲清空：closesocket 并释放槽位
  if (c.clientReadEof && c.upstreamReadEof && c.c2uLen == 0 && c.u2cLen == 0) {
    closeConnection(c, "relay finished", 0, "E_OK", "");
  }
}
```
条件：见卡头前提；转发阶段两端套接字均为非阻塞，`select` 仅在对应方向缓冲为空时把源端加入读集合，并在缓冲非空时把目的端加入写集合；空闲超过 120 s 由 `checkTimeouts` 关闭。
检测/噪声：转发期间主机套接字表表现为两对已连接套接字（客户端↔代理、代理↔上游）与长会话；干净半关闭时对端先收到 FIN（本端 `shutdown(SD_SEND)`），反向流继续；`session.done` 的 `bytes` 为双向字节之和，非系统遥测。

### 12. accept 入队、超时检查、控制台停止与 select 事件循环

本段是服务主循环：`acceptNew` 循环取完监听队列，分配槽位与 `streamId` 并设置 10 s 握手截止时刻，槽位满时关闭新连接记 `client.limit`；`checkTimeouts` 扫描全部槽位，处理握手/请求 10 s、connect 5 s（先回 `REP=04`）、转发空闲 120 s 超时；`runServer` 构建读/写/异常 `fd_set`，`select` 就绪后按状态分发 accept、握手、请求、connect 与转发，停止标志置位后关闭监听与全部活动会话。

```cpp
// 内嵌SOCKS5代理.cpp 第 12/13 段：accept 入队、超时检查、控制台停止与 select 事件循环
// acceptNew：循环取完监听队列；无空闲槽位时立即关闭新连接并记 client.limit；
// 每条新连接分配 streamId、设 10 s 握手截止时刻并记 accept.ok(DEBUG)。
void acceptNew() {
  for (;;) {
    sockaddr_storage from{}; int fromLen = static_cast<int>(sizeof(from));
    SOCKET s = accept(g_listen, reinterpret_cast<sockaddr*>(&from), &fromLen);
    if (s == INVALID_SOCKET) {
      int e = WSAGetLastError();
      if (e == WSAEWOULDBLOCK) return;
      // 取出队列时连接已被重置等：记 WARN 后返回主循环
      emitLog(2, "WARN", "accept.failed", 2, "accept failed",
              (std::string("E_NET: ") + wsaErrName(e)).c_str(), formatPeer(from));
      return;
    }
    setNonBlocking(s);
    int slot = allocSlot();
    if (slot < 0) {
      // 槽位全占用：不排队，立即关闭新连接并记 E_RATE_LIMIT
      closesocket(s);
      emitLog(2, "WARN", "client.limit", 2, "connection limit reached; new connection closed",
              "E_RATE_LIMIT: 64 active connection slots in use", formatPeer(from));
      continue;
    }
    Conn& c = g_conns[slot];
    c = Conn{}; // 复用槽位前清空全部字段（含 8 KiB 缓冲）
    c.used = true; c.slot = slot;
    c.streamId = g_nextStreamId++;
    c.client = s;
    c.state = State::kGreetingHeader;
    c.startTick = nowMs();
    c.deadline = c.startTick + kHandshakeTimeoutMs;
    c.lastActivity = c.startTick;
    c.peerAddr = formatPeer(from);
    emitLog(0, "DEBUG", "accept.ok", 0, "client accepted: stream=" + std::to_string(c.streamId), nullptr, c.peerAddr);
  }
}
// checkTimeouts：扫描在用槽位；握手/请求 10 s 与 connect 5 s 超时关闭（connect 超时先回 REP=04），
// 转发阶段 120 s 无收发流量关闭；每类超时记 timeout 事件（rc=2、E_TIMEOUT）。
void checkTimeouts() {
  uint64_t now = nowMs();
  for (int i = 0; i < kMaxConns; ++i) {
    Conn& c = g_conns[i];
    if (!c.used) continue;
    if (isGreetingOrAuth(c.state) || isRequestState(c.state)) {
      if (now >= c.deadline) {
        emitLog(2, "WARN", "timeout", 2, "handshake timeout: stream=" + std::to_string(c.streamId),
                "E_TIMEOUT: handshake or request stage exceeded 10s", c.peerAddr);
        closeConnection(c, "handshake timeout", 2, "E_TIMEOUT", "handshake or request stage exceeded 10s");
      }
    } else if (c.state == State::kConnecting) {
      if (now >= c.deadline) {
        // 连接阶段超时按本卡 REP 集合回 04 主机不可达，日志短码保留 E_TIMEOUT
        emitLog(2, "WARN", "timeout", 2,
                "connect timeout: stream=" + std::to_string(c.streamId) + " target=" + c.targetHost + ":" +
                std::to_string(c.targetPort), "E_TIMEOUT: non-blocking connect exceeded 5s", c.peerAddr);
        if (sendReplyFrame(c, kRepHostUnreach, nullptr))
          closeConnection(c, "connect timeout", 2, "E_TIMEOUT", "non-blocking connect exceeded 5s");
      }
    } else if (c.state == State::kRelay) {
      if (now - c.lastActivity >= kRelayIdleMs) {
        closeConnection(c, "relay idle timeout", 2, "E_TIMEOUT", "relay idle exceeded 120s");
      }
    }
  }
}
// ctrlHandler：控制台 Ctrl+C/Ctrl+Break/关闭/关机事件只置停止标志，由事件循环在 200 ms 切片内收尾。
BOOL WINAPI ctrlHandler(DWORD ev) {
  if (ev == CTRL_C_EVENT || ev == CTRL_BREAK_EVENT || ev == CTRL_CLOSE_EVENT || ev == CTRL_SHUTDOWN_EVENT) {
    InterlockedExchange(&g_stop, 1);
    return TRUE;
  }
  return FALSE;
}
// runServer：创建监听套接字并进入 select 事件循环直到 g_stop 置位；返回 0（E_OK）。
// 失败分支：openListener/select 失败抛 CardError（E_NET/E_PERM/E_ARG）由 main 记 fatal；
// 会话级失败与超时在各自分支关闭单连接，不终止主进程；退出前关闭监听与全部活动会话。
int runServer(const Config& cfg) {
  g_listen = openListener(cfg);
  emitLog(1, "INFO", "listen.ok", 0, "SOCKS5 listening: " + cfg.socksHost + ":" +
          std::to_string(cfg.socksPort) + " method=" + (cfg.authRequired ? "0x02" : "0x00"));
  SetConsoleCtrlHandler(ctrlHandler, TRUE);
  while (!InterlockedCompareExchange(&g_stop, 0, 0)) {
    fd_set rfds, wfds, efds;
    FD_ZERO(&rfds); FD_ZERO(&wfds); FD_ZERO(&efds);
    FD_SET(g_listen, &rfds);
    // 按连接状态登记读/写/异常集合：握手/请求读客户端，connect 看上游写与异常，转发按缓冲登记
    for (int i = 0; i < kMaxConns; ++i) {
      Conn& c = g_conns[i];
      if (!c.used) continue;
      if (isGreetingOrAuth(c.state) || isRequestState(c.state)) {
        FD_SET(c.client, &rfds);
      } else if (c.state == State::kConnecting) {
        FD_SET(c.upstream, &wfds); FD_SET(c.upstream, &efds);
      } else if (c.state == State::kRelay) {
        if (!c.clientReadEof && c.c2uLen == 0) FD_SET(c.client, &rfds);
        if (!c.upstreamReadEof && c.u2cLen == 0) FD_SET(c.upstream, &rfds);
        if (c.u2cLen > 0) FD_SET(c.client, &wfds);
        if (c.c2uLen > 0) FD_SET(c.upstream, &wfds);
      }
    }
    timeval tv{0, static_cast<long>(kSelectSliceMs * 1000)};
    int ready = select(0, &rfds, &wfds, &efds, &tv);
    if (ready == SOCKET_ERROR) {
      int e = WSAGetLastError();
      // 被信号中断时重试；其他致命错误抛 E_NET 结束服务
      if (e == WSAEINTR) continue;
      throw CardError(2, "E_NET", std::string("select failed: ") + wsaErrName(e));
    }
    if (ready > 0 && FD_ISSET(g_listen, &rfds)) acceptNew();
    // 逐个处理就绪连接；处理函数可能关闭当前连接，之后不再访问该引用
    for (int i = 0; i < kMaxConns; ++i) {
      Conn& c = g_conns[i];
      if (!c.used) continue;
      bool cr = ready > 0 && FD_ISSET(c.client, &rfds);
      bool cw = ready > 0 && FD_ISSET(c.client, &wfds);
      if (c.state == State::kConnecting) {
        bool uw = ready > 0 && FD_ISSET(c.upstream, &wfds);
        bool ue = ready > 0 && FD_ISSET(c.upstream, &efds);
        if (uw || ue) handleConnectReady(c);
        continue;
      }
      if (isGreetingOrAuth(c.state)) {
        if (cr) advanceHandshake(c, cfg);
        continue;
      }
      if (isRequestState(c.state)) {
        if (cr) advanceRequest(c);
        continue;
      }
      if (c.state == State::kRelay) {
        bool ur = ready > 0 && FD_ISSET(c.upstream, &rfds);
        bool uw = ready > 0 && FD_ISSET(c.upstream, &wfds);
        if (cr || cw || ur || uw) pumpRelay(c, cr, ur);
      }
    }
    checkTimeouts();
  }
  // 停止标志置位：先关监听，再关闭全部活动会话并记 session.done，最后输出 server.stop
  closesocket(g_listen); g_listen = INVALID_SOCKET;
  for (int i = 0; i < kMaxConns; ++i) {
    if (g_conns[i].used) closeConnection(g_conns[i], "server stopping", 0, "E_OK", "");
  }
  emitLog(1, "INFO", "server.stop", 0, "listener closed and connections cleaned up");
  return 0;
}
```
条件：见卡头前提；`runServer` 只在配置校验与 `WSAStartup(2.2)` 成功后调用；停止依赖控制台事件（Ctrl+C/Ctrl+Break），不使用全局停止标志之外的方法。
检测/噪声：服务启动后主机可见 `127.0.0.1:<SOCKS_PORT>` 的 `LISTEN` 套接字与对应进程 PID；槽位满时新客户端连上即被关闭并伴随 `client.limit`；`select` 每 200 ms 唤醒一次做超时检查；停止后监听口消失并逐个写 `session.done` 与 `server.stop`。

### 13. 纯内存自检、入口与异常兜底

本段提供 `check` 与 `runSelftest`：仅用合成内存夹具验证应答帧编码（IPv4/IPv6/失败帧）、`REP` 映射、方法选择、请求头分类（含 BIND/UDP 回 `07`、未知 `ATYP` 回 `08`、坏 `VER` 直接关闭）、域名语法与常量时间凭据比较，不创建套接字、不解析 DNS。`WsaGuard` 以 RAII 管理 `WSAStartup/WSACleanup`，`main` 依次处理 `--help`、Winsock 初始化、配置合并、`--selftest` 与 `runServer`，并分层捕获 `CardError`、标准异常与未知异常。

```cpp
// 内嵌SOCKS5代理.cpp 第 13/13 段：纯内存自检、Winsock RAII 与 main 异常兜底
// check：自检断言；失败抛 CardError(3,"E_VERIFY")，不依赖 NDEBUG 下会被移除的 assert。
void check(bool cond, const char* what) {
  if (!cond) throw CardError(3, "E_VERIFY", std::string("selftest failed: ") + what);
}
// runSelftest：纯内存断言；不创建套接字、不解析 DNS、不监听；覆盖应答帧、REP 映射、方法选择、
// 请求头、域名规则与常量时间凭据比较；失败抛 E_VERIFY(3)，成功向 stdout 打印摘要。
void runSelftest() {
  uint8_t frame[22] = {};
  // 失败/未知绑定地址回 10 字节 IPv4 0.0.0.0:0 帧
  size_t n = buildReply(kRepCmdNotSupported, nullptr, frame);
  check(n == 10 && frame[0] == 0x05 && frame[1] == 0x07 && frame[2] == 0x00 && frame[3] == 0x01,
        "REP 07 frame layout");
  // IPv4 绑定地址 127.0.0.1:45678 回 10 字节，端口为大端 0xB2 0x6E
  sockaddr_storage b4{};
  sockaddr_in* s4 = reinterpret_cast<sockaddr_in*>(&b4);
  s4->sin_family = AF_INET; s4->sin_port = htons(45678);
  s4->sin_addr.s_addr = htonl(0x7F000001u);
  n = buildReply(kRepOk, &b4, frame);
  check(n == 10 && frame[1] == 0x00 && frame[4] == 127 && frame[5] == 0 && frame[6] == 0 &&
        frame[7] == 1 && frame[8] == 0xB2 && frame[9] == 0x6E, "IPv4 success reply");
  // IPv6 绑定地址 ::1:8443 回 22 字节、ATYP=4，端口大端 0x20 0xFB
  sockaddr_storage b6{};
  sockaddr_in6* s6 = reinterpret_cast<sockaddr_in6*>(&b6);
  s6->sin6_family = AF_INET6; s6->sin6_port = htons(8443); s6->sin6_addr.s6_addr[15] = 1;
  n = buildReply(kRepOk, &b6, frame);
  check(n == 22 && frame[3] == 0x04 && frame[20] == 0x20 && frame[21] == 0xFB, "IPv6 success reply");
  // REP 映射：拒绝 05、网络不可达 03、主机不可达 04、超时归 04 且短码 E_TIMEOUT、其他 01
  check(mapConnectError(WSAECONNREFUSED).rep == 0x05, "REP refused map");
  check(mapConnectError(WSAENETUNREACH).rep == 0x03, "REP net unreachable map");
  check(mapConnectError(WSAEHOSTUNREACH).rep == 0x04, "REP host unreachable map");
  check(mapConnectError(WSAETIMEDOUT).rep == 0x04 &&
        std::strcmp(mapConnectError(WSAETIMEDOUT).code, "E_TIMEOUT") == 0, "REP timeout map");
  check(mapConnectError(WSAEINVAL).rep == 0x01, "REP general failure map");
  // 方法选择：无认证只选 00、认证只选 02，模式不匹配返回 false
  uint8_t m[2] = {0x00, 0x02}, sel = 0;
  check(chooseMethod(m, 2, false, sel) && sel == 0x00, "no-auth method choice");
  check(chooseMethod(m, 2, true, sel) && sel == 0x02, "userpass method choice");
  uint8_t onlyNo[1] = {0x00};
  check(!chooseMethod(onlyNo, 1, true, sel), "auth mode rejects no-auth only");
  // 请求头分类：BIND/UDP 回 07、未知 ATYP 回 08、坏 VER 直接关闭、CONNECT 域名继续解析
  uint8_t rep = 0;
  check(classifyRequestHeader(0x05, 0x02, 0x00, 0x01, rep) == ReqAction::kRejectReply && rep == 0x07,
        "BIND returns REP 07");
  check(classifyRequestHeader(0x05, 0x03, 0x00, 0x01, rep) == ReqAction::kRejectReply && rep == 0x07,
        "UDP ASSOCIATE returns REP 07");
  check(classifyRequestHeader(0x05, 0x01, 0x00, 0x09, rep) == ReqAction::kRejectReply && rep == 0x08,
        "unsupported ATYP returns REP 08");
  check(classifyRequestHeader(0x04, 0x01, 0x00, 0x01, rep) == ReqAction::kRejectClose,
        "bad VER closes silently");
  check(classifyRequestHeader(0x05, 0x01, 0x00, 0x03, rep) == ReqAction::kParseAddr,
        "CONNECT domain accepted");
  // 域名语法：合法名通过，首连字符、空标签与斜杠拒绝
  check(validDomainName(reinterpret_cast<const uint8_t*>("lab.test"), 8), "valid domain");
  check(!validDomainName(reinterpret_cast<const uint8_t*>("-bad.test"), 9), "leading hyphen rejected");
  check(!validDomainName(reinterpret_cast<const uint8_t*>("a..test"), 7), "empty label rejected");
  check(!validDomainName(reinterpret_cast<const uint8_t*>("a/b"), 3), "slash rejected");
  // 常量时间凭据比较：合成测试字符串，成功与不匹配各验一次
  std::string cu = "lab-test-user", cp = "lab-test-pass";
  const char* u = "lab-test-user";
  const char* p = "lab-test-pass";
  check(authCheck(reinterpret_cast<const uint8_t*>(u), std::strlen(u), cu,
                  reinterpret_cast<const uint8_t*>(p), std::strlen(p), cp), "auth success");
  const char* bad = "lab-test-pax";
  check(!authCheck(reinterpret_cast<const uint8_t*>(u), std::strlen(u), cu,
                   reinterpret_cast<const uint8_t*>(bad), std::strlen(bad), cp), "auth mismatch rejected");
  std::printf("selftest ok: reply=ok rep_map=ok method=ok request_header=ok domain=ok auth_cmp=ok network_io=0\n");
}
// WsaGuard：RAII 包装 WSAStartup(2.2)/WSACleanup；ready 为 false 表示初始化或版本协商失败。
struct WsaGuard {
  bool ready = false;
  WsaGuard() {
    WSADATA d{};
    int rc = WSAStartup(MAKEWORD(2, 2), &d);
    // 要求返回 2.2 版本，避免使用旧版行为
    ready = (rc == 0 && LOBYTE(d.wVersion) == 2 && HIBYTE(d.wVersion) == 2);
  }
  ~WsaGuard() { if (ready) WSACleanup(); }
};
// main：程序入口；--help 不初始化 Winsock；其余路径初始化 Winsock、合并配置、自检或运行服务；
// 分层捕获 CardError/std::exception/未知异常，统一输出 fatal 日志并返回 D02 退出码 0–4。
int main(int argc, char** argv) {
  try {
    Options o = parseArgs(argc, argv);
    if (o.help) { usage(); return 0; }
    WsaGuard wsa;
    if (!wsa.ready) throw CardError(2, "E_NET", "WSAStartup(2.2) failed");
    emitLog(1, "INFO", "wsa.ready", 0, "Winsock 2.2 initialized");
    Config cfg = loadConfig(o);
    if (o.selftest) {
      runSelftest();
      emitLog(1, "INFO", "selftest.ok", 0, "in-memory helper selftest passed; no socket I/O");
      return 0;
    }
    return runServer(cfg);
  } catch (const CardError& e) {
    // 受控错误按自带退出码与短码记 fatal
    emitLog(3, "ERROR", "fatal", e.code, "aborted",
            (std::string(e.shortCode) + ": " + e.detail).c_str());
    return e.code;
  } catch (const std::exception& e) {
    // 未预期标准异常归 E_INTERNAL(2)
    emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
    return 2;
  } catch (...) {
    emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
    return 2;
  }
}
```
条件：见卡头前提；`--selftest` 仍执行 `parseArgs` 与 `loadConfig`（默认配置/回环默认值与凭据配对规则照常校验），自检内部字符串 `"lab-test-user"`/`"lab-test-pass"` 仅为内存夹具，不写日志、不用于运行期凭据。
检测/噪声：`--selftest` 不调用 `socket`/`bind`/`connect`/`getaddrinfo`，无监听、无出站连接、无 DNS 查询；成功时 stdout 一行摘要、stderr 一条 `selftest.ok`、退出码 0，断言失败写 `fatal`（`rc=3`、`E_VERIFY`）并以 3 结束。

## 预期行为与失败分支

隔离靶场复现顺序（只使用 `127.0.0.1` 与自建本机测试服务）：

1. **离线自检**：按「校验：」行运行 `内嵌SOCKS5代理.exe --selftest`。期望 stdout 打印 `selftest ok: reply=ok rep_map=ok method=ok request_header=ok domain=ok auth_cmp=ok network_io=0`，`stderr` 一条 `selftest.ok`，退出码 0；全程不监听、不联网。
2. **无认证模式启动**：临时目录保留上文 `cskf.json`，确认当前 shell 未设置 `CSKF_PROXY_USER`/`CSKF_PROXY_PASS`，运行 `内嵌SOCKS5代理.exe --config cskf.json`。`stderr` 依次出现 `wsa.ready`、`config.loaded`（`method=0x00 creds=none`）、`listen.ok`；`Get-NetTCPConnection -State Listen -LocalPort 1080` 应显示 `LocalAddress=127.0.0.1` 及本次进程 PID。
3. **认证模式与会话成功链**：在当前 shell 临时设置 `CSKF_PROXY_USER='<PROXY_USER>'`、`CSKF_PROXY_PASS='<PROXY_PASS>'` 后以同一配置启动，`config.loaded` 记 `method=0x02 creds=env:***`。用 [SOCKS5 CONNECT 客户端](../transport/SOCKS5_CONNECT客户端.md)（R-C2X-73，凭据同样从其 `CSKF_SOCKS_USER`/`CSKF_SOCKS_PASS` 环境变量读取）或自建测试客户端指向 `127.0.0.1:1080`，目标为本机自建测试 TCP 服务（例如 `127.0.0.1:8080`，或解析到回环的 `lab.test`）。预期依次看到 `05 02`、`01 00`、`05 01 00 <ATYP> <目标> <端口>`、`05 00 00 01 <BND.ADDR> <BND.PORT>`，随后 `connect.ok` 与双向转发；客户端半关闭后上游收到 FIN，对端回包结束后本端向客户端半关闭，`session.done` 记 `reason=relay finished`、`rc=0` 与双向 `bytes`。
4. **拒绝分支**：客户端完成握手后发送 `05 03 00 01 ...`（UDP ASSOCIATE）或 `05 02 00 01 ...`（BIND），应收 `05 07 00 01 00 00 00 00 00 00` 并断开；发送 `ATYP=0x09` 的请求收 `05 08`；认证模式下只声明 `0x00` 的方法列表收 `05 FF`；访问未监听的目标端口（自建测试服务未启动）收 `05 05`。上述均只结束该会话，服务继续监听。
5. **停止**：在运行窗口按 Ctrl+C，期望活动会话逐个记 `session.done`（`reason=server stopping`），最后一条 `server.stop`，退出码 0，重查端口无监听。

| 场景 | 程序行为与 SOCKS 应答 | 进程退出码（或会话日志 rc） | 短码 / 主要事件 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不初始化 Winsock、不读配置 | 0 | `E_OK` |
| `--selftest` 通过 | 仅内存断言，stdout 摘要，无 socket I/O | 0 | `E_OK`（`selftest.ok`） |
| 默认 `./cskf.json` 不存在 | 跳过 JSON 层，继续用环境/默认为回环 `127.0.0.1:1080` 启动 | 常驻 | `E_OK`（`config.default_missing` WARN） |
| 未知参数/缺值；显式 `--proxy-user`/`--proxy-pass`；显式配置不存在；JSON 非空凭据；凭据只设一项或超 255 字节；主机非回环字面量；端口越界；`log_level` 非枚举；命令行端口非十进制 | 在打开监听前拒绝，不联网 | 1 | `E_ARG`（`fatal`） |
| JSON 空、超 1 MiB、含 BOM、非 UTF-8、语法错、重复键、顶层非对象、尾随内容 | 文件层解析失败，不监听 | 3 | `E_JSON`（`fatal`） |
| JSON 已知字段类型/数字形式不符；`CSKF_SOCKS_PORT` 非十进制 | 合并层类型/词法失败，不监听 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件读取权限被拒；`bind` 返回 `WSAEACCES` | 读取或绑定被拒 | 4 | `E_PERM`（`fatal`） |
| `WSAStartup(2.2)` 失败；`socket`/`bind`（非权限）/`listen`/运行期 `select` 失败 | 启动或事件循环失败退出；未成功启动时无监听残留 | 2 | `E_NET`（`fatal`） |
| 问候 `VER!=0x05` 或 `NMETHODS=0` | 不回正常 SOCKS 应答，直接关闭该连接 | 常驻（会话 rc=3） | `E_VERSION` / `E_VERIFY`（`greeting.failed`） |
| 方法列表不含允许方法（认证模式无 `0x02`；无认证模式无 `0x00`） | 回 `05 FF` 后关闭，绝不切换另一模式 | 常驻（会话 rc=4） | `E_AUTH`（`auth.failed`） |
| RFC 1929 `VER!=0x01` / `ULEN=0` / `PLEN=0` | 回 `01 01` 后关闭 | 常驻（会话 rc=3 或 4） | `E_VERSION` / `E_AUTH`（`auth.failed`） |
| RFC 1929 用户名或口令不匹配 | 回 `01 01` 后关闭；比较后清零暂存 | 常驻（会话 rc=4） | `E_AUTH`（`auth.failed`） |
| `CMD=2` BIND、`CMD=3` UDP ASSOCIATE 或任意非 `0x01` 命令 | 立即回 `05 07 00 01 00 00 00 00 00 00`，不读残余地址、直接关连接；不开 UDP 或第二监听 | 常驻（会话 rc=3） | `E_TYPE`（`request.rejected`） |
| `ATYP` 非 `0x01/0x03/0x04` | 回 `05 08 00 01 00 00 00 00 00 00` 后关连接 | 常驻（会话 rc=3） | `E_TYPE`（`request.rejected`） |
| 域名长度 0、非法域名语法、目标端口 0 | 回 `05 01 ...` 后关闭，不发起 DNS 或 connect | 常驻（会话 rc=3） | `E_VERIFY`（`request.rejected`） |
| 请求阶段或握手阶段读字段中途断开/超时 | 断开时不回新应答；超时回无应答关闭并记 `timeout` | 常驻（会话 rc=2） | `E_NET` / `E_TIMEOUT`（`timeout`/`session.done`） |
| `getaddrinfo` 失败 | 回 `05 04 ...` 后关闭 | 常驻（会话 rc=2） | `E_NET`（`connect.failed`） |
| 目标连接被拒 / 主机不可达 / 网络不可达 / 其他失败 | 分别回 `05 05` / `05 04` / `05 03` / `05 01` 后关闭 | 常驻（会话 rc=2） | `E_NET`（`connect.failed`） |
| 非阻塞 connect 超过 5 s | 回 `05 04 ...` 后关闭（本卡 REP 集合内归主机不可达） | 常驻（会话 rc=2） | `E_TIMEOUT`（`timeout`、`connect.failed` 不触发） |
| 转发成功并干净半关闭 | 双向转发、两侧 EOF 且缓冲清空后关闭两端并释放槽位 | 常驻（会话 rc=0） | `E_OK`（`connect.ok`、`session.done`） |
| 转发中套接字错误或空闲超过 120 s | 关闭两端并释放槽位；空闲超时记 `session.done` `rc=2` | 常驻（会话 rc=2） | `E_NET` / `E_TIMEOUT`（`session.done`） |
| 64 个槽位全占用时新连接到达 | 立即关闭新连接，不排队、不回 SOCKS 应答 | 常驻（事件 rc=2） | `E_RATE_LIMIT`（`client.limit`） |
| Ctrl+C/Ctrl+Break 停止或内部未预期异常 | 停止：关监听、关活动会话、记 `server.stop`；异常：`fatal` | 停止 0；异常 2 | `E_OK` / `E_INTERNAL` |

## 对应检测观测

以下按清单行、RFC 1928/1929 字节布局与库内资料静态整理；本卡未加载 Sigma/Suricata/Zeek 规则实测，规则文件名、阈值与窗口**写卡时回填**。

- **本机监听端口与非预期进程**：在 Windows 用 `Get-NetTCPConnection -State Listen -LocalPort <SOCKS_PORT> | Select-Object LocalAddress,LocalPort,OwningProcess` 查监听项，再用 `Get-CimInstance Win32_Process -Filter "ProcessId=<pid>"` 核对 `ExecutablePath`、`CommandLine`、`ParentProcessId`；重点看「**回环地址（127.0.0.1/::1）上的非标准高位端口监听**」与**进程路径在用户临时目录、名称与业务无关、父进程是控制通道/植入体进程**的组合。进程启动可见 Sysmon 1 `ProcessCreate`（`Image`、`CommandLine`、`ParentImage`、`Hashes`）；因凭据只走环境变量，`CommandLine` 不含口令，但 `--config` 路径会留下。Sysmon 3 `NetworkConnect` 默认关闭，需在靶场开启后记录出站连接（`Image`、`ProcessGuid`、`DestinationIp`、`DestinationPort`）；回环连接在 Sysmon 3 与部分 ETW 提供程序中的记录随版本变化，需用 `Microsoft-Windows-Kernel-Network`（`TcpIp`）ETW 或主机回环抓包补齐。字段与启用方式见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **经控制通道的多路复用流量与连接图**：该服务端通常不直接暴露给外部，而是操作端把多条内层 SOCKS 会话复用到控制通道（见 [操作端 SOCKS5 中继卡](../代理链/SOCKS5中继握手与转发.md)与 [SOCKS5 CONNECT 客户端](../transport/SOCKS5_CONNECT客户端.md)），在目标主机上表现为「控制通道进程/线程向 `127.0.0.1:<SOCKS_PORT>` 新建多条客户端连接，随后**同一进程**向多个内网目标发起出站 TCP」。检测重点不是孤立的一条内网连接，而是同一 PID/`ProcessGuid` 在会话窗口内先建立回环入站连接、再向多个 `DestinationIp`/端口扇出，且出站连接时长与入站会话时间窗口嵌套、字节量近似镜像（入站上行 ≈ 下一跳出站字节，目标回包 ≈ 回环下行）。在 Zeek `conn.log`、NetFlow/IPFIX 或探针中可把回环会话与下一跳出站会话按时间与字节配对；跨主机的完整路径需结合控制通道流量（如 HTTPS/WebSocket 隧道）观测，并对应 `T1572`。代理链两侧的流 ID（本卡 `stream=<n>` 日志、中继卡会话标识）只在各自日志中出现，需用时间戳与目标地址关联。
- **明文 SOCKS5 协议线索**：回环接口抓包或流重组后可读明文协商字节。方法协商为 `05 <NMETHODS> <METHODS...>`，服务端回 `05 00`（无认证）或 `05 02`（用户名口令）或 `05 FF`；`05 02` 之后是 RFC 1929 子协商 `01 <ULEN> <USER> <PLEN> <PASS>` 与 `01 00`/`01 01`，凭据在回环流上同样是明文，属高价值敏感数据，抓包证据须按脱敏规则隔离。请求头为 `05 01 00 <ATYP>` 后跟目标地址与 2 字节大端端口（`ATYP=1` 4 字节 IPv4、`3` 域名、`4` 16 字节 IPv6）；应答为 `05 <REP> 00 <ATYP> <BND>`。按流提取「`05 01 00` + 目标 + 紧随 `05 00/01/03/04/05/07/08`」可区分正常代理使用、越权探测（大量 `05 07`/`05 08`）与认证失败/猜测（`01 01` 后紧跟 FIN/RST）。不要仅凭单个数据包首字节 `0x05` 告警（分段与合包噪声高）；HTTP 明文代理的 ASCII `CONNECT host:port HTTP/1.1` 与 SOCKS5 二进制帧不要混写规则。
- **日志与主机遥测交叉印证**：本卡自产 JSONL 中 `connect.ok`/`session.done`/`request.rejected`/`auth.failed`/`timeout` 带 `stream`、`remote_addr`、`bytes`、`duration_ms`，可与套接字表、ETW TCP 事件、DNS 查询（`getaddrinfo` 由代理进程发起，域名模式在代理侧解析器可见）对照；自产日志可能被关闭或重定向，必须与独立遥测交叉验证。内网目标看到的源地址是运行本卡的主机接口地址，原始客户端身份只存在于控制通道会话侧与中继卡日志中。
- **认证失败、探测与误报基线**：企业内网常见的合规 `ssh -D` 本地动态转发、浏览器/开发调试代理、漏洞扫描器与经批准的 SOCKS5 跳板同样产生 `0x05` 首包、回环监听与连接扇出。判定应组合：监听仅回环但进程路径不在白名单、非工作时间启动、与已知控制通道进程同源、认证失败后立即成功、短时间跨多个内网网段/端口扇出；不要仅凭监听 1080 端口或出现 SOCKS 字节一刀切封禁。本卡无认证模式更应视为高危部署配置（仅限受控实验），可作为配置基线检查项。
- **ATT&CK 映射与库内链接**：
  - **T1090.001（Proxy: Internal Proxy）**，<https://attack.mitre.org/techniques/T1090/001/>：在已控制主机上以内嵌代理代表操作端访问内网其他主机，正对应本卡的内部代理语义；若经外部多级代理扩展涉及 `T1090.003`，本卡不以此为主编号。
  - **T1572（Protocol Tunneling）**，<https://attack.mitre.org/techniques/T1572/>：SOCKS5 会话承载在控制通道（或再包一层 TLS）内穿过边界，观测面包括隧道入口、回环 SOCKS 端口与目标扇出三段。
  - 库内衔接：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（代理/隧道流量层次与连接关联）、[代理出口检查](../../../协议命令卡/代理出口检查.md)（`socks5`/`socks5h` 首字节与代理日志观测）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（隔离运行与证据边界）、[SOCKS5 CONNECT 客户端](../transport/SOCKS5_CONNECT客户端.md)（客户端侧字节流与 DNS/Sysmon 视角）、[SOCKS5 中继握手与转发](../代理链/SOCKS5中继握手与转发.md)（操作端中继侧观测与流 ID 对接）。本卡专属成品 Sigma/Suricata 规则 ID、文件名与阈值：**写卡时回填**。

## 清理与回滚

- **停止自建进程并复验端口**：在运行窗口按 Ctrl+C，期望 `server.stop` 与退出码 0。若需强制停止，先定位 PID 并核对是本实验二进制：`$owningPid = (Get-NetTCPConnection -LocalPort 1080 -State Listen).OwningProcess; Get-CimInstance Win32_Process -Filter "ProcessId=$owningPid"`，确认 `ExecutablePath` 后再 `Stop-Process -Id $owningPid`；随后 `Get-NetTCPConnection -LocalPort 1080 -State Listen -ErrorAction SilentlyContinue` 应无本次监听，上游测试服务也用同样方法停止并核对端口释放。
- **删除编译与配置产物**：删除 `内嵌SOCKS5代理.exe`、`.obj`、临时 `cskf.json` 与重定向的 `.jsonl` 日志；确认仓库目录只保留本卡 Markdown，无二进制、日志、捕获文件或配置残留。若使用过自建回环测试服务，关闭该进程并删除其临时文件。
- **清除测试凭据与环境变量**：关闭实验 shell 最彻底；若继续使用当前 shell，精确清除本卡涉及的变量。Bash：`unset CSKF_PROXY_USER CSKF_PROXY_PASS CSKF_CONFIG CSKF_SOCKS_HOST CSKF_SOCKS_PORT CSKF_LOG_LEVEL`，再用 `env | grep '^CSKF_'` 核对（同机其他靶场会话只核对本次设置项）。PowerShell：`Remove-Item Env:CSKF_PROXY_USER,Env:CSKF_PROXY_PASS,Env:CSKF_CONFIG,Env:CSKF_SOCKS_HOST,Env:CSKF_SOCKS_PORT,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`，再用 `Get-ChildItem Env:CSKF_*` 核对。未写入用户级/系统级环境时无需恢复注册表。
- **抓包与凭据脱敏**：RFC 1929 用户名口令在回环流上明文传输，实验 `.pcap/.pcapng`、ETW 记录或原始日志若含凭据字节，只留靶场受控临时盘，对外归档前删除或替换凭据字节，仅保留长度/摘要与协议字段；不在正式卡或版本库中保留副本。
- **恢复观测配置**：程序自身不改系统代理、防火墙、服务、计划任务或注册表，无需回滚这些系统项。若为观测临时开启 Sysmon 3/22、ETW 会话或抓包工具，测试后恢复测试前的 Sysmon 配置、停止自建 ETW 会话并删除临时 `.etl`/`.evtx` 副本，复验配置与基线一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)「代码卡」与 [写作规范](../../../../../项目文档/写作规范.md)：7 字段卡头、按职责分段与详尽注释、收尾四节与写入边界。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：四层配置优先级、C++ 编译宏注入、JSON Lines 固定字段与脱敏、退出码 0–4 与 `E_*` 短码、Windows SDK/MSVC 依赖基线。清单行的 4 个专用占位符尚未登记进 D02 第 2 节固定表，本卡在占位符表标明来源，未修改公共约定文件。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 第 343 行 R-C2X-137 清单行（本次按任务限制只写目标 Markdown，未运行 git、未改清单或 README；认领行仍为原状态，由协调方按交接流程处理）、[控制通道代码卡 README](README.md)（目录定位阅读）。
- [SOCKS5 CONNECT 客户端](../transport/SOCKS5_CONNECT客户端.md)（R-C2X-73）与 [SOCKS5 中继握手与转发](../代理链/SOCKS5中继握手与转发.md)（R-C2X-108）：客户端侧与操作端中继侧的 SOCKS5 字节流、RFC 1929 认证、`REP` 映射、流 ID 对接与 Sysmon/DNS 观测口径；本卡为同协议的内嵌服务端实现。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[代理出口检查](../../../协议命令卡/代理出口检查.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：代理流量观测层次、Sysmon 事件字段与靶场停止条件（均为静态阅读核对）。

### 标准与官方文档（离线核对编号与 API 语义，未实时抓取网页；核对日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 / 本卡核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| RFC 1928: SOCKS Protocol Version 5 | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc1928> | 1996-03；`VER=0x05`/`NMETHODS`/`0x00`/`0x02`/`0xFF`、`CMD=1` CONNECT/`2` BIND/`3` UDP ASSOCIATE、`RSV=0x00`、`ATYP=1/3/4`、`REP=0x00`–`0x08` 与应答 `BND.ADDR`/`BND.PORT` 字段边界 | IETF/RFC Editor 文档版权条款（见原文） |
| RFC 1929: Username/Password Authentication for SOCKS V5 | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc1929> | 1996-03；子协商 `VER=0x01`、`ULEN`/`PLEN` 1–255、`STATUS=0x00` 成功与非 0 失败、失败后关闭连接 | IETF/RFC Editor 文档版权条款（见原文） |
| RFC 8259: The JavaScript Object Notation (JSON) Data Interchange Format | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc8259> | STD 90（2017-12）；对象语法、字符串转义与 UTF-8 边界（配置不允许注释与尾随逗号） | IETF Trust / RFC Editor 条款 |
| Winsock functions（`socket`/`bind`/`listen`/`accept`/`select`/`connect`/`getsockopt`/`shutdown`/`closesocket`/`getaddrinfo`/`getsockname`/`ioctlsocket`） | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/winsock/winsock-functions> | Windows SDK 10.0.22621 语义：非阻塞 `connect` 返回 `WSAEWOULDBLOCK` 并以写/异常集合与 `SO_ERROR` 判定结果、`shutdown(SD_SEND)` 半关闭、`FD_SETSIZE` 与 `fd_set` 容量、`getaddrinfo` 候选遍历 | Microsoft 文档 CC BY 4.0 |
| Windows Sockets 2 / `select`（`FD_SET`/`FD_SETSIZE` 说明） | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-select> | Windows 上 `fd_set` 为固定容量数组，容量由编译期 `FD_SETSIZE` 决定，调用前须先放大容量 | Microsoft 文档 CC BY 4.0 |
| Sysmon events（事件 1、3、22） | Microsoft Sysinternals / Microsoft Learn | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | `ProcessCreate`（1）、`NetworkConnect`（3，默认禁用）、`DnsQuery`（22）字段名与启用前提；回环覆盖随版本/配置变化，未实机核验 | Microsoft 文档 CC BY 4.0 |
| MITRE ATT&CK：T1090.001 Internal Proxy；T1572 Protocol Tunneling | The MITRE Corporation | <https://attack.mitre.org/techniques/T1090/001/> ；<https://attack.mitre.org/techniques/T1572/> | 子技术/技术编号与名称；仅作出处标注与映射，规则阈值未回填 | CC BY-SA 4.0 |

### 许可

本卡文字与所附 C++17 源码（含自检夹具与全部补写注释）为项目原创内容，采用 MIT 许可。文中引用的 RFC 编号与标准文本归 IETF/RFC Editor 及其权利方，Winsock 与 Windows 文档归 Microsoft，Sysmon 文档归 Microsoft Sysinternals，ATT&CK 编号与名称归 The MITRE Corporation，均仅作事实核对与出处标注，未复制其受许可约束的长段原文或代码。示例中的 `127.0.0.1`、`lab.test`、端口、时间戳、字节数与 `"lab-test-user"`/`"lab-test-pass"` 自检字符串均为回环地址、保留测试域名或合成非秘密夹具，不含真实域名、公网 IP、真实凭据、令牌或密钥。
取得/核对日期：2026-12-23；证据状态：`文档核对`（未执行编译、`--selftest` 运行或回环抓包实测）。



