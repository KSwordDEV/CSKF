# 命名管道 P2P 通信（R-C2X-07）

语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x 工具集）`cl`、Windows SDK 10.0.22621（`windows.h`、`namedpipeapi.h`、`fileapi.h`、`sddl.h`）、系统库 `kernel32.lib` 与 `advapi32.lib`（`ConvertStringSecurityDescriptorToSecurityDescriptorW`/`LocalFree`），无第三方依赖 ｜ 前提与权限：仅已授权隔离靶场或本机回环、自有进程之间；普通用户权限即可创建管道并设置安全描述符，不写注册表、不安装服务、不设持久化；远程访问仅在服务端显式 `--allow-remote` 且目标机 SMB 服务可达（445/TCP，旧环境 139/TCP）、防火墙放行、客户端持有目标机可用的登录凭据时成立 ｜ 动作：服务端 `ConvertStringSecurityDescriptorToSecurityDescriptorW → CreateNamedPipeW(PIPE_ACCESS_DUPLEX|FILE_FLAG_OVERLAPPED|FILE_FLAG_FIRST_PIPE_INSTANCE, PIPE_TYPE_BYTE|PIPE_READMODE_BYTE|PIPE_WAIT|PIPE_REJECT_REMOTE_CLIENTS) → ConnectNamedPipe → 重叠 ReadFile/WriteFile 长度前缀帧回显 → DisconnectNamedPipe → 再 ConnectNamedPipe`；客户端 `CreateFileW(\\\\.\\pipe\\<PIPE_NAME>)（ERROR_PIPE_BUSY 时 WaitNamedPipeW）→ WriteFile/ReadFile → 校验回显 → CloseHandle` ｜ 占位符：`<PIPE_NAME>`、`<MAX_FRAME>` ｜ 证据状态：文档核对

## 用途、输入与输出

本卡是命名管道点对点（P2P）通道的最小可编译骨架，对应需求行 R-C2X-07，源文件保存为 `命名管道P2P.cpp`（UTF-8 无 BOM）。同一个可执行文件提供两种模式：`--server` 创建命名管道实例并循环接受连接，`--client` 连接已有管道。服务端先构造 SDDL 安全描述符，调用 `CreateNamedPipeW` 建立唯一的双向字节模式实例（`FILE_FLAG_OVERLAPPED` 用于超时与取消），在 `ConnectNamedPipe` 上与一个客户端建立会话，然后按帧读入并原样回显，客户端关闭、空闲超时或收到停止信号后用 `DisconnectNamedPipe` 结束会话，同一句柄回到 `ConnectNamedPipe` 等待下一个客户端（因此单个服务端可以顺序服务多个客户端）。客户端用 `CreateFileW` 以 `OPEN_EXISTING` 打开 `\\.\pipe\<PIPE_NAME>`（或远程 `\\<SERVER_NAME>\pipe\<PIPE_NAME>`），实例全忙时用 `WaitNamedPipeW` 等待，连上后按帧写入载荷并读回一帧，逐字节比对回显后关闭句柄。

帧格式与 [协议与帧格式约定](../协议与帧格式约定.md)（D03）第 2 节的长度前缀帧一致：4 字节大端长度 `N` 加 `N` 字节载荷，`0 < N <= <MAX_FRAME>`；D03 第 4.2 节把命名管道通道的默认编码列为 `length-prefix`。本卡默认载荷是演示用 JSON `{"demo":"named-pipe","seq":{seq}}`，**不是** D03 信封，服务端只回显、不解析 JSON；把一条 D03 信封的 UTF-8 JSON 放进载荷即可原样走通这条通道，信封字段的校验与应答由接入方在 `serve_session()` 的回显段替换。本卡不使用 [server/API契约](../server/API契约.md)（D04）的 `/register`、`/poll`、`/result` 与 HTTP：占位符、配置注入、日志字段与退出码按 D02。

安全边界：本卡只用于已授权的隔离靶场、本机回环或自有进程之间；源码默认值只指向本机管道 `\\.\pipe\cskf-lab-pipe`，不写真实主机名、凭据、令牌与密钥。默认安全描述符只授予本机 SYSTEM、Administrators 与对象所有者，并且默认带 `PIPE_REJECT_REMOTE_CLIENTS` 拒绝远程客户端；只有显式 `--allow-remote` 才接受远程 SMB 连接并把管道权限授予 Authenticated Users，该开关仅限隔离靶场。程序不执行命令、不创建进程、不写磁盘（日志由使用者重定向到受控文件），也不调用 `ImpersonateNamedPipeClient`。

输入：

- 配置：2 个占位符（见下表），按 D02 优先级 `命令行 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并。`<PIPE_NAME>` 不在 D02 第 2 节的固定占位符表内，是需求行给出的通道专属占位符，本卡按 D02 的同一规则声明它的 JSON 字段 `pipe_name`、环境变量 `CSKF_PIPE_NAME` 与编译期宏 `CSKF_PIPE_NAME_DEFAULT`，并补充命令行 `--pipe-name`；字符集收紧为 `[A-Za-z0-9._-]`，长度 1–247，不得为 `.` 或 `..`（加上 `\\.\pipe\` 前缀后不超过文档规定的 256 字符，且不含反斜杠、空格与控制字符，避免日志与控制台注入）。`<MAX_FRAME>` 沿用 D02 的 `max_frame` / `CSKF_MAX_FRAME` / `CSKF_MAX_FRAME_DEFAULT`，范围 1024–4194304，默认 1048576。
- 命令行：服务端 `--server`、`--allow-remote`、`--max-sessions N`（0–1000000，默认 0 表示直到 Ctrl+C）、`--idle-timeout SEC`（1–86400，默认 60，会话读空闲超时也是写超时）；客户端 `--client`、`--server-name HOST`（默认 `.` 表示本机，其他值为主机名，经 SMB 连接 `\\HOST\pipe\<PIPE_NAME>`）、`--count N`（1–10000，默认 1，自检用帧数）、`--payload TEXT`（默认 `{"demo":"named-pipe","seq":{seq}}`，`{seq}` 逐帧替换为序号）、`--timeout SEC`（1–3600，默认 10，客户端连接总超时与单帧等待超时）；两者共用 `--pipe-name NAME`、`--max-frame BYTES`、`--config PATH`、`--help`（或 `-h`）。`--server` 与 `--client` 必须且只能给一个；与模式不符的选项（如服务端配 `--payload`、客户端配 `--max-sessions`）按 `E_ARG` 退出 1。
- 对端：本机自测时对端就是同一程序的另一半；程序不实现 D04 服务端，也不连接任何外部服务。远程实验时目标机须运行 `--server --allow-remote`，客户端用 `--server-name` 指向该主机。

输出：

- 管道字节流：每帧 `4 字节大端 N + N 字节载荷`；服务端把收到的载荷原样发回，客户端比对回显；载荷超过 `<MAX_FRAME>` 在发送前被拒，长度 `N=0` 或 `N>max_frame` 的帧被服务端判为非法并断开。
- 日志：JSON Lines 写到 `stderr`（每行一个对象，UTF-8 无 BOM），字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，以 `Z` 结尾）、`level`、`component` 固定为 `namedpipe`、`event`、`session_id`（本卡无 D04 会话，固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（≤256 字符，单行），可选的 `err`（短码加原因）、`bytes`、`duration_ms`。不写载荷原文；DEBUG 级别只记前 16 字节的十六进制前缀（`frame.recv.hex`）。日志级别不提供配置，`DEBUG` 及以上全部输出。
- 退出码：`0` 成功（达到 `--max-sessions`/`--count` 或 Ctrl+C/Ctrl+Break 正常停止），`1` 参数或配置错误（`E_ARG`），`2` 网络、超时或管道不可用（`E_NET`、`E_TIMEOUT`、`E_INTERNAL`），`3` 帧、JSON 或校验错误（`E_FRAME`、`E_JSON`、`E_VERIFY`），`4` 权限或访问被拒（`E_PERM`）。

### 占位符、行内映射与配置注入

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行 |
| --- | --- | --- | --- | --- | --- |
| `<PIPE_NAME>` | string，默认 `cskf-lab-pipe`，1–247 字符，`[A-Za-z0-9._-]`，非 `.`/`..`（D02 固定表外，本卡声明的通道专属占位符） | `pipe_name` | `CSKF_PIPE_NAME` | `CSKF_PIPE_NAME_DEFAULT` | `--pipe-name` |
| `<MAX_FRAME>` | uint32 字节，默认 `1048576`（1024–4194304） | `max_frame` | `CSKF_MAX_FRAME` | `CSKF_MAX_FRAME_DEFAULT` | `--max-frame` |

需求行的两个行内写法在本卡中的落点（D03 第 8.3 节要求把保留的差异写进「预期行为与失败分支」）：`<PIPE_NAME>` 在服务端拼成 `\\.\pipe\<PIPE_NAME>`，在客户端本机模式同样是 `\\.\pipe\<PIPE_NAME>`，远程模式拼成 `\\<SERVER_NAME>\pipe\<PIPE_NAME>`（需求行写的 `CreateFile(\\\\.\\pipe\\<PIPE_NAME>)` 即本机形式；源码字符串字面量中反斜杠成对转义）。`<MAX_FRAME>` 用作长度前缀 `N` 的上限与客户端单帧载荷上限。

配置文件路径按 `--config` > `CSKF_CONFIG` > 编译默认 `./cskf.json`（宏 `CSKF_CONFIG_DEFAULT`）解析；显式指定但不存在或不可读退出 1（`E_ARG`），默认路径不存在则跳过文件层只合并环境变量与默认值。配置文件必须 UTF-8 无 BOM、不超过 1 MiB、顶层为 JSON 对象、不得有重复键；语法错误退出 3（`E_JSON`），字段类型不符退出 3（`E_VERIFY`），白名单之外的字段记一条 `WARN` `config.unknown`（只记数量，不打印字段值）后忽略。示例值均为隔离靶场值：

```json
{
  "pipe_name": "cskf-lab-pipe",
  "max_frame": 1048576
}
```
条件：仅用于已授权的隔离靶场或单机回环测试；`pipe_name` 只用本卡自定的演示名，不写真实主机上的服务名或带主机名的管道名；含靶场专用值的配置文件不入库。
检测/噪声：配置文件本身不是网络检测对象；存放在磁盘上时 Sysmon 11（FileCreate）只在创建/写入时留记录，需要时另行检查文件内容与权限；日志与配置不要放进版本库。

日志示例（字段与顺序取自程序实际输出格式；时间戳与二进制名为虚构示例值）：

```jsonl
{"ts":"2026-12-22T08:00:00.100Z","level":"INFO","component":"namedpipe","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=server pipe=cskf-lab-pipe max_frame=1048576 timeout_s=10 idle_timeout_s=60 allow_remote=no config_file=no"}
{"ts":"2026-12-22T08:00:00.110Z","level":"INFO","component":"namedpipe","event":"pipe.create","session_id":"","task_id":"","rc":0,"msg":"named pipe created: \\\\.\\pipe\\cskf-lab-pipe instances=1 byte_mode=yes remote=reject"}
{"ts":"2026-12-22T08:00:00.250Z","level":"INFO","component":"namedpipe","event":"pipe.connect","session_id":"","task_id":"","rc":0,"msg":"client connected"}
{"ts":"2026-12-22T08:00:00.251Z","level":"INFO","component":"namedpipe","event":"frame.recv","session_id":"","task_id":"","rc":0,"msg":"frame received","bytes":29,"duration_ms":0}
{"ts":"2026-12-22T08:00:00.251Z","level":"DEBUG","component":"namedpipe","event":"frame.recv.hex","session_id":"","task_id":"","rc":0,"msg":"first bytes: 7b2264656d6f223a226e616d65642d70","bytes":29}
{"ts":"2026-12-22T08:00:00.251Z","level":"DEBUG","component":"namedpipe","event":"frame.echo","session_id":"","task_id":"","rc":0,"msg":"echo frame sent","bytes":29,"duration_ms":0}
{"ts":"2026-12-22T08:00:00.252Z","level":"INFO","component":"namedpipe","event":"pipe.disconnect","session_id":"","task_id":"","rc":0,"msg":"client closed the pipe"}
{"ts":"2026-12-22T08:00:00.252Z","level":"INFO","component":"namedpipe","event":"pipe.session.end","session_id":"","task_id":"","rc":0,"msg":"session ended","duration_ms":0}
```

条件：日志为服务端 JSON Lines 输出的虚构示例，时间戳、管道名与载荷均为靶场示意值；日志只重定向到仅当前用户可读写的受控文件，用完删除。
检测/噪声：日志是本程序自产记录，不是系统遥测；排查时按 `event`（如 `pipe.connect`、`frame.recv`、`frame.echo`、`pipe.session.end`）与 `rc` 过滤，`err` 只含短码与简短原因，不写载荷原文。

客户端侧同一轮通信的日志（节选）：

```jsonl
{"ts":"2026-12-22T08:00:00.200Z","level":"INFO","component":"namedpipe","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=client pipe=cskf-lab-pipe max_frame=1048576 timeout_s=10 idle_timeout_s=60 target=local config_file=no"}
{"ts":"2026-12-22T08:00:00.230Z","level":"INFO","component":"namedpipe","event":"pipe.connect","session_id":"","task_id":"","rc":0,"msg":"connected to local pipe after attempts=1"}
{"ts":"2026-12-22T08:00:00.250Z","level":"DEBUG","component":"namedpipe","event":"frame.send","session_id":"","task_id":"","rc":0,"msg":"request frame sent","bytes":29,"duration_ms":0}
{"ts":"2026-12-22T08:00:00.252Z","level":"INFO","component":"namedpipe","event":"frame.reply","session_id":"","task_id":"","rc":0,"msg":"echo reply verified","bytes":29,"duration_ms":1}
{"ts":"2026-12-22T08:00:00.253Z","level":"INFO","component":"namedpipe","event":"pipe.stop","session_id":"","task_id":"","rc":0,"msg":"client finished frames=1"}
```
条件：日志输出到 `stderr`，分析时重定向到受控文件（仅当前用户可读写，用完删除）；每条一行完整 JSON，可用 `jq -c .` 校验。
检测/噪声：日志是本机自产记录，不是系统遥测；排查时按 `event`（`config.loaded`、`config.unknown`、`pipe.create`、`pipe.connect`、`pipe.busy`、`pipe.retry`、`frame.recv`、`frame.recv.hex`、`frame.echo`、`frame.send`、`frame.invalid`、`frame.incomplete`、`frame.reply`、`pipe.idle`、`pipe.disconnect`、`pipe.session.end`、`pipe.error`、`pipe.stop`、`fatal`）与 `rc` 过滤，`err` 只含短码与 Win32 错误号或简短原因，不含载荷。

### 命名规则、管道模式与远程前提

**命名规则。** 服务端只能使用本机形式 `\\.\pipe\<PIPE_NAME>`；客户端本机用同一形式，远程用 `\\<ServerName>\pipe\<PipeName>`。管道名由对象管理器放在 `\Device\NamedPipe` 下，不区分大小写，完整名称不超过 256 字符，`<PIPE_NAME>` 部分不得含反斜杠；这些规则来自 Microsoft Learn 的 Pipe Names 与 `CreateNamedPipeW` 页面。管道不是文件系统对象，不会在磁盘上留下文件，其访问控制由创建时的安全描述符决定。远程写法中的 `ServerName` 换成 `.` 时等价于本机；远程连接实际经过 SMB 会话（见下文），客户端以当前登录用户的凭据完成网络登录。

**字节模式与消息模式。** 本卡固定 `PIPE_TYPE_BYTE | PIPE_READMODE_BYTE`：管道是字节流，`ReadFile` 可能只返回请求长度的一部分，没有消息边界，也不会出现 `ERROR_MORE_DATA`，帧边界由 4 字节长度前缀自行维护（`read_exact`/`write_all` 按分片拼齐）。消息模式（`PIPE_TYPE_MESSAGE`、`PIPE_READMODE_MESSAGE`）保留写入单位、读缓冲区不足时返回 `ERROR_MORE_DATA`，但要求读写两端模式配合，且单消息大小受管道缓冲与配额限制；D03 长度前缀帧本身自带定界，`<MAX_FRAME>` 最大可达 4194304 字节，靠多次重叠读写拼接更简单，因此不选消息模式。按文档，管道客户端句柄默认处于字节读模式，与管道类型无关；本卡不再调用 `SetNamedPipeHandleState` 切换。

**阻塞等待、重叠 I/O 与 `PIPE_NOWAIT` 的取舍。** 本卡选择 `PIPE_WAIT`（默认阻塞等待模式）加 `FILE_FLAG_OVERLAPPED`：句柄以重叠方式打开后，`ConnectNamedPipe`、`ReadFile`、`WriteFile` 立即返回，未完成时得到 `ERROR_IO_PENDING`，程序在关联事件上以 100 ms 为片循环等待，每片检查总超时与停止标志，超时或 Ctrl+C 时先 `CancelIoEx` 再用 `GetOverlappedResult(..., TRUE)` 等内核回收，保证栈上缓冲区在函数返回后仍然有效。这样既有阻塞模式省 CPU 的特点，又能实现客户端总超时、服务端空闲超时与快速取消。`PIPE_NOWAIT` 是非阻塞等待模式，文档说明它只为兼容 Microsoft LAN Manager 2.0 而保留，**不应**用来实现异步 I/O：在 `PIPE_NOWAIT` 下没有客户端时 `ConnectNamedPipe` 立即以 `ERROR_PIPE_LISTENING` 返回，`ReadFile` 无数据时以 `ERROR_NO_DATA` 返回，调用方只能反复轮询，造成 CPU 空转；而且它与 `FILE_FLAG_OVERLAPPED` 叠加时行为复杂。因此本卡任何模式下都不使用 `PIPE_NOWAIT`；只有面向 LAN Manager 2.0 兼容、或明确要写单线程轮询式工具且自带退避休眠的场景才可能考虑它，本卡不提供该开关。

**安全描述符与 ACL。** `CreateNamedPipeW` 的 `lpSecurityAttributes` 传 `NULL` 时使用默认安全描述符：文档说明默认 ACL 授予 LocalSystem、Administrators 与 Creator Owner 完全控制，并允许 Everyone 与匿名读取，这对本卡过宽。本卡用 `ConvertStringSecurityDescriptorToSecurityDescriptorW` 从 SDDL 构造受保护的 DACL：本机模式为 `D:P(A;;0x12019b;;;SY)(A;;0x12019b;;;BA)(A;;0x12019b;;;OW)`，即 `SY`（LocalSystem）、`BA`（Builtin Administrators）、`OW`（对象所有者）拥有掩码 `0x12019B`（`FILE_READ_DATA|FILE_WRITE_DATA|FILE_READ_EA|FILE_WRITE_EA|FILE_READ_ATTRIBUTES|FILE_WRITE_ATTRIBUTES|READ_CONTROL|SYNCHRONIZE`）。掩码故意不含 `FILE_CREATE_PIPE_INSTANCE`（0x4，它同时是 `FILE_GENERIC_WRITE` 的一部分），配合 `FILE_FLAG_FIRST_PIPE_INSTANCE` 使同用户的其他进程无法抢先或追加同名实例，重复启动的服务端会得到 `ERROR_ACCESS_DENIED`。`--allow-remote` 时在 DACL 末尾追加 `(A;;0x12019b;;;AU)`，把同一权限授予 Authenticated Users，这在域环境里范围很大，只用于隔离靶场；默认模式不给 `AU`、`AN`（匿名）与 `NETWORK` 任何权限，再由 `PIPE_REJECT_REMOTE_CLIENTS` 在管道层拒绝远程连接。文档也建议本地专用的命名管道拒绝 NETWORK 访问或改用本地 RPC，本卡的默认配置正是这样。

**远程 SMB 访问前提。** 当客户端用 `--server-name <SERVER_NAME>` 连接 `\\<SERVER_NAME>\pipe\<PIPE_NAME>` 时，命名管道请求封装在 SMB 会话里，需要同时满足：

- 目标机 SMB 服务器可用：`LanmanServer` 运行并监听 445/TCP（SMB2/SMB3）；139/TCP 只用于 SMB1/NetBIOS 旧路径，SMB2 及以上不使用 137–139 端口（Microsoft Learn 的 SMB 安全流量与 SMB 功能说明页面；Windows 11 24H2 与 Windows Server 2025 的默认防火墙规则已不再包含 NetBIOS 137–139）。防火墙须放行“文件和打印机共享”对应的 445 入站规则。
- 服务端进程以 `--allow-remote` 启动，使 DACL 含 `AU` 且管道模式为 `PIPE_ACCEPT_REMOTE_CLIENTS`；否则远程 `CreateFileW` 会被拒（`E_PERM`，退出 4）或直接连不上。
- **登录与授权**：客户端使用当前登录用户的凭据经 Kerberos/NTLM 完成网络登录（目标机 Security 4624 `LogonType 3`），该用户须被允许“从网络访问此计算机”且能通过管道 DACL（默认即 Authenticated Users）；匿名或 Guest 登录被拒时客户端得到 `ERROR_ACCESS_DENIED`。
- **SMB 签名与会话保护**：SMB 签名用会话密钥对报文做完整性校验（SMB 2.02 为 HMAC-SHA-256，SMB 3.0 为 AES-CMAC，Windows 11/Server 2022 起支持 AES-128-GMAC）；域控制器默认要求签名，Windows 11 24H2 与 Server 2025 起可审计不支持签名的客户端并把默认签名策略收紧（Microsoft Learn 的 SMB signing overview 与 SMB 功能说明页面）。SMB 3.1.1 还提供预认证完整性校验。本卡不在应用层加密或认证载荷，默认演示 JSON 以明文进入管道，远程段是否受保护取决于靶场的签名/加密配置；若靶场要求 SMB 加密需另行开启，本卡不代为设置。
- 主机侧可见性：远程访问会在目标机留下 SMB 网络登录与 IPC$ 共享访问记录（见「对应检测观测」）；本机回环访问不产生网络登录。

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `命名管道P2P.cpp`（UTF-8 无 BOM），只包含标准库与 Windows SDK 头文件，不依赖卡内未给出的头文件或二进制；各段中文注释说明用途、参数含义、分支与失败处理。请按代码块原样保存（文件名只用 ASCII 即可避免命令行代码页问题）。

```cpp
// 命名管道P2P.cpp
// R-C2X-07 命名管道 P2P 通信骨架（C++17 / MSVC x64）
// 服务端调用链：CreateNamedPipe -> ConnectNamedPipe -> ReadFile/WriteFile 循环 -> DisconnectNamedPipe -> 回到 ConnectNamedPipe
// 客户端调用链：CreateFile(\\\\.\\pipe\\<PIPE_NAME>)（忙时 WaitNamedPipe）-> WriteFile/ReadFile -> CloseHandle
// 帧格式：4 字节大端长度 N（1 <= N <= <MAX_FRAME>）+ N 字节载荷，与 R-C2X-D03 第 2 节的长度前缀帧一致；
//         默认载荷是演示 JSON（不是 D03 信封），把一条 D03 信封的 UTF-8 JSON 放进载荷即可直接承载。
// 安全边界：仅用于已授权隔离靶场、自有进程或本机回环；默认只建本机管道并用 PIPE_REJECT_REMOTE_CLIENTS 拒绝远程；
//           不写真实主机名、凭据、令牌与密钥。

#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10/11：使用 CancelIoEx、PIPE_REJECT_REMOTE_CLIENTS 等 Vista+ 接口
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <sddl.h>  // ConvertStringSecurityDescriptorToSecurityDescriptorW（advapi32.lib）

#include <algorithm>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <exception>
#include <string>
#include <utility>
#include <vector>

#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "kernel32.lib")

// 旧 SDK 头文件可能没有这两个远程客户端模式常量；数值取自 Win32 文档与 winbase.h。
#ifndef PIPE_REJECT_REMOTE_CLIENTS
#define PIPE_REJECT_REMOTE_CLIENTS 0x00000008
#endif
#ifndef PIPE_ACCEPT_REMOTE_CLIENTS
#define PIPE_ACCEPT_REMOTE_CLIENTS 0x00000000
#endif

// ---------------------------------------------------------------------------
// 一、编译期默认值与运行常量
// 默认值只用于单机回环或隔离靶场；命令行 > CSKF_* 环境变量 > JSON 字段 > 本处宏。
// ---------------------------------------------------------------------------
#ifndef CSKF_PIPE_NAME_DEFAULT
#define CSKF_PIPE_NAME_DEFAULT "cskf-lab-pipe"  // 仅本机靶场示例名，不含主机名与凭据
#endif
#ifndef CSKF_MAX_FRAME_DEFAULT
#define CSKF_MAX_FRAME_DEFAULT 1048576  // 与 D03 <MAX_FRAME> 默认值一致（1 MiB）
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif

namespace {

const char* kComponent = "namedpipe";  // 日志 component：小写短名，本卡固定
const char* kDefaultPayload = "{\"demo\":\"named-pipe\",\"seq\":{seq}}";

const DWORD kPipeBufferSize = 65536;         // nOutBufferSize/nInBufferSize：每方向 64 KiB 内核缓冲，小于 1 MiB 帧时由多次读写补齐
const DWORD kDefaultPipeTimeoutMs = 5000;    // nDefaultTimeOut：客户端用 NMPWAIT_USE_DEFAULT_WAIT 时生效；本卡客户端显式传毫秒
const DWORD kOvWaitSliceMs = 100;            // 重叠 I/O 等待分片：每片检查一次停止标志，便于 Ctrl+C 后快速退出
const DWORD kClientBusyWaitMs = 1000;        // ERROR_PIPE_BUSY 时单次 WaitNamedPipe 的等待上限（不超过剩余总超时）
const size_t kMaxConfigBytes = 1024 * 1024;  // 配置文件上限 1 MiB（D02）
const size_t kIoChunkBytes = 1u << 20;       // 单次重叠 ReadFile/WriteFile 的最大字节数（1 MiB）

// 进程级停止标志：Ctrl+C / Ctrl+Break / 控制台关闭时置 1；重叠等待分片与休眠分片都会检查它。
volatile LONG g_stop = 0;
BOOL WINAPI ctrl_handler(DWORD ctrl_type) {
    if (ctrl_type == CTRL_C_EVENT || ctrl_type == CTRL_BREAK_EVENT || ctrl_type == CTRL_CLOSE_EVENT) {
        InterlockedExchange(&g_stop, 1);
        return TRUE;
    }
    return FALSE;
}

inline bool stop_requested() {
    return InterlockedCompareExchange(&g_stop, 0, 0) != 0;
}

// 所有重叠 I/O 共用的手动重置事件：单线程顺序等待，每次发起 I/O 前 ResetEvent。
HANDLE g_ov_event = nullptr;

// 致命错误：携带进程退出码（0–4）与错误短码（E_*），由 main 统一记日志并按退出码返回。
struct Fatal {
    int code;
    std::string err;
    std::string msg;
};

[[noreturn]] void fatal(int code, const std::string& err, const std::string& msg) {
    throw Fatal{code, err, msg};
}

// ---------------------------------------------------------------------------
// 二、编码与时间辅助
// ---------------------------------------------------------------------------

// 严格 UTF-8 校验：拒绝过长编码、代理项码点与超过 U+10FFFF 的序列（配置 JSON 必须是合法 UTF-8）。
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
        if (i + need >= n) return false;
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

// RFC 3339 UTC 毫秒时间戳，形如 2026-12-22T08:00:00.123Z（带 Z，不用本地时区）。
std::string utc_now_ms_str() {
    SYSTEMTIME st;
    GetSystemTime(&st);
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  static_cast<unsigned>(st.wYear), static_cast<unsigned>(st.wMonth), static_cast<unsigned>(st.wDay),
                  static_cast<unsigned>(st.wHour), static_cast<unsigned>(st.wMinute), static_cast<unsigned>(st.wSecond),
                  static_cast<unsigned>(st.wMilliseconds));
    return std::string(buf);
}

// 单行化并按字节截断日志短句（msg ≤256 字符、不含换行）；截断点回退到 UTF-8 字符边界。
std::string one_line(const std::string& s) {
    std::string out;
    out.reserve(s.size());
    for (const char c : s) {
        if (c == '\r' || c == '\n') out.push_back(' ');
        else out.push_back(c);
    }
    if (out.size() > 256) {
        size_t cut = 256;
        while (cut > 0 && (static_cast<unsigned char>(out[cut]) & 0xC0) == 0x80) --cut;
        out.resize(cut);
    }
    return out;
}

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

// ---------------------------------------------------------------------------
// 三、JSON Lines 日志（D02 第 4 节；输出到 stderr）
// 本卡没有 D04 会话/任务上下文，session_id 与 task_id 固定为空串；不写载荷原文。
// ---------------------------------------------------------------------------
void log_event(const char* level, const char* event, int rc, const std::string& msg,
               const std::string& err = std::string(), long long bytes = -1, long long duration_ms = -1) {
    std::string line;
    line.reserve(256);
    line += "{\"ts\":";
    json_escape(line, utc_now_ms_str());
    line += ",\"level\":";
    json_escape(line, level);
    line += ",\"component\":\"";
    line += kComponent;
    line += "\",\"event\":";
    json_escape(line, event);
    line += ",\"session_id\":\"\",\"task_id\":\"\",\"rc\":";
    line += std::to_string(rc);
    line += ",\"msg\":";
    json_escape(line, one_line(msg));
    if (!err.empty()) {
        line += ",\"err\":";
        json_escape(line, err);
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

// 载荷只记长度与前 16 字节十六进制（D02 第 4.3 节脱敏规则），供 DEBUG 排查。
std::string payload_prefix_hex(const std::string& s) {
    static const char* kHex = "0123456789abcdef";
    std::string out;
    const size_t n = std::min<size_t>(s.size(), 16);
    out.reserve(n * 2);
    for (size_t i = 0; i < n; ++i) {
        const unsigned char c = static_cast<unsigned char>(s[i]);
        out.push_back(kHex[c >> 4]);
        out.push_back(kHex[c & 0x0F]);
    }
    return out;
}

// 休眠分片（每片 ≤200ms）以便 Ctrl+C 后快速退出；ms 为总毫秒数。
void sleep_interruptible(long long ms) {
    const long long end = static_cast<long long>(GetTickCount64()) + ms;
    for (;;) {
        if (stop_requested()) return;
        const long long now = static_cast<long long>(GetTickCount64());
        if (now >= end) return;
        const long long remain = end - now;
        Sleep(static_cast<DWORD>(std::min<long long>(remain, 200)));
    }
}

// 客户端重试退避：200ms 起，按 2 的幂递增，上限 2000ms；用于管道未创建或 SMB 暂不可达时。
long long client_backoff_ms(int attempt) {
    if (attempt < 1) attempt = 1;
    const int shift = std::min(attempt - 1, 4);
    long long ms = 200LL << shift;
    if (ms > 2000) ms = 2000;
    return ms;
}

// ---------------------------------------------------------------------------
// 四、最小 JSON 解析器（只用于读取配置文件的顶层对象；严格 RFC 8259）
// 顶层字段按类型捕获为字符串、整数或其他；嵌套值完整校验语法并拒绝重复键。
// ---------------------------------------------------------------------------
struct JsonVal {
    enum Kind { STR, INT, OTHER } kind = OTHER;
    std::string s;
    long long i = 0;
};

class JsonDocParser {
public:
    explicit JsonDocParser(const std::string& text) : t_(text) {}

    // 解析整个文本，顶层必须是对象；成功时把顶层键值按出现顺序写入 out。
    bool parse_top_object(std::vector<std::pair<std::string, JsonVal>>& out, std::string& err) {
        skip_ws();
        if (p_ >= t_.size() || t_[p_] != '{') { err = "top-level JSON must be an object"; return false; }
        if (!parse_object(0, &out, err)) return false;
        skip_ws();
        if (p_ != t_.size()) { err = "trailing data after JSON value"; return false; }
        return true;
    }

private:
    const std::string& t_;
    size_t p_ = 0;

    void skip_ws() {
        while (p_ < t_.size()) {
            const char c = t_[p_];
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n') ++p_;
            else break;
        }
    }

    static int hex_val(char c) {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    }

    // 把 Unicode 码点按 UTF-8 追加到输出；拒绝代理项码点与超过 U+10FFFF 的值。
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

    bool parse_literal(const char* lit, std::string& err) {
        const size_t n = std::strlen(lit);
        if (t_.compare(p_, n, lit) != 0) { err = "invalid JSON literal"; return false; }
        p_ += n;
        return true;
    }

    // 数字严格按 RFC 8259 语法校验；无小数与指数且落在 long long 内时记为 INT，否则记为 OTHER。
    bool parse_number(JsonVal* out, std::string& err) {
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
        bool frac_or_exp = false;
        if (p_ < t_.size() && t_[p_] == '.') {
            frac_or_exp = true;
            ++p_;
            if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') { err = "invalid fraction in number"; return false; }
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        }
        if (p_ < t_.size() && (t_[p_] == 'e' || t_[p_] == 'E')) {
            frac_or_exp = true;
            ++p_;
            if (p_ < t_.size() && (t_[p_] == '+' || t_[p_] == '-')) ++p_;
            if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') { err = "invalid exponent in number"; return false; }
            while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
        }
        if (out) {
            *out = JsonVal();
            if (!frac_or_exp) {
                const std::string raw = t_.substr(start, p_ - start);
                errno = 0;
                char* end = nullptr;
                const long long v = std::strtoll(raw.c_str(), &end, 10);
                if (errno == ERANGE || end != raw.c_str() + raw.size()) { err = "integer out of range"; return false; }
                out->kind = JsonVal::INT;
                out->i = v;
            }
        }
        return true;
    }

    bool parse_value(int depth, JsonVal* out, std::string& err) {
        if (depth > 32) { err = "JSON nesting too deep"; return false; }
        skip_ws();
        if (p_ >= t_.size()) { err = "unexpected end of JSON"; return false; }
        const char c = t_[p_];
        if (c == '{') {
            if (out) *out = JsonVal();
            return parse_object(depth, nullptr, err);
        }
        if (c == '[') {
            if (out) *out = JsonVal();
            return parse_array(depth, err);
        }
        if (c == '"') {
            std::string s;
            if (!parse_string(s, err)) return false;
            if (out) {
                *out = JsonVal();
                out->kind = JsonVal::STR;
                out->s = std::move(s);
            }
            return true;
        }
        if (c == 't') { if (out) *out = JsonVal(); return parse_literal("true", err); }
        if (c == 'f') { if (out) *out = JsonVal(); return parse_literal("false", err); }
        if (c == 'n') { if (out) *out = JsonVal(); return parse_literal("null", err); }
        if (c == '-' || (c >= '0' && c <= '9')) return parse_number(out, err);
        err = "unexpected character in JSON";
        return false;
    }

    // cap 非空时捕获这一层对象的键值（仅顶层使用）；嵌套对象 cap 为空但仍拒绝重复键。
    bool parse_object(int depth, std::vector<std::pair<std::string, JsonVal>>* cap, std::string& err) {
        if (depth > 32) { err = "JSON nesting too deep"; return false; }
        ++p_;  // '{'
        std::vector<std::string> seen;
        skip_ws();
        if (p_ < t_.size() && t_[p_] == '}') { ++p_; return true; }
        for (;;) {
            skip_ws();
            std::string key;
            if (!parse_string(key, err)) return false;
            for (const auto& k : seen) {
                if (k == key) { err = "duplicate key in JSON object"; return false; }
            }
            seen.push_back(key);
            skip_ws();
            if (p_ >= t_.size() || t_[p_] != ':') { err = "expected ':' in object"; return false; }
            ++p_;
            JsonVal val;
            if (!parse_value(depth + 1, cap ? &val : nullptr, err)) return false;
            if (cap) cap->emplace_back(std::move(key), std::move(val));
            skip_ws();
            if (p_ >= t_.size()) { err = "unterminated object"; return false; }
            if (t_[p_] == ',') { ++p_; continue; }
            if (t_[p_] == '}') { ++p_; return true; }
            err = "expected ',' or '}' in object";
            return false;
        }
    }

    bool parse_array(int depth, std::string& err) {
        if (depth > 32) { err = "JSON nesting too deep"; return false; }
        ++p_;  // '['
        skip_ws();
        if (p_ < t_.size() && t_[p_] == ']') { ++p_; return true; }
        for (;;) {
            if (!parse_value(depth + 1, nullptr, err)) return false;
            skip_ws();
            if (p_ >= t_.size()) { err = "unterminated array"; return false; }
            if (t_[p_] == ',') { ++p_; continue; }
            if (t_[p_] == ']') { ++p_; return true; }
            err = "expected ',' or ']' in array";
            return false;
        }
    }
};

// ---------------------------------------------------------------------------
// 五、配置读取、合并与校验（D02 第 2、3 节：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏）
// ---------------------------------------------------------------------------
struct Config {
    bool server = false;                        // --server：创建管道等待客户端
    bool client = false;                        // --client：连接已有管道
    std::string pipe_name = CSKF_PIPE_NAME_DEFAULT;  // <PIPE_NAME>：管道名（不含 \\.\pipe\ 前缀）
    unsigned int max_frame = static_cast<unsigned int>(CSKF_MAX_FRAME_DEFAULT);  // <MAX_FRAME>：长度前缀上限
    std::string server_name = ".";              // 客户端目标： "." 本机；其他值按 \\\\<server_name>\\pipe\\<PIPE_NAME> 经 SMB
    bool allow_remote = false;                  // --allow-remote：服务端接受远程 SMB 客户端（仅隔离靶场）
    long long count = 1;                        // 客户端发送帧数（回显自检用）
    long long max_sessions = 0;                 // 服务端服务完多少个会话后退出；0 表示直到 Ctrl+C
    unsigned int timeout_s = 10;                // 客户端连接总超时与单帧等待超时（秒）
    unsigned int idle_timeout_s = 60;           // 服务端单会话读空闲超时（秒），也是服务端写超时
    std::string payload = kDefaultPayload;      // 客户端帧载荷（可含 {seq} 占位，逐帧替换为序号）
};

void print_usage() {
    std::fputs(
        "usage:\n"
        "  namedpipe --server [--pipe-name NAME] [--max-frame BYTES] [--max-sessions N]\n"
        "           [--idle-timeout SEC] [--allow-remote] [--config PATH]\n"
        "  namedpipe --client [--pipe-name NAME] [--max-frame BYTES] [--server-name HOST]\n"
        "           [--count N] [--payload TEXT] [--timeout SEC] [--config PATH]\n"
        "  namedpipe --help\n"
        "placeholders: <PIPE_NAME> via --pipe-name / CSKF_PIPE_NAME / JSON pipe_name /\n"
        "              CSKF_PIPE_NAME_DEFAULT; <MAX_FRAME> via --max-frame / CSKF_MAX_FRAME /\n"
        "              JSON max_frame / CSKF_MAX_FRAME_DEFAULT.\n"
        "defaults are loopback-only lab values (pipe cskf-lab-pipe, max_frame 1048576).\n",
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

// 管道名校验：1–247 字符，仅 [A-Za-z0-9._-]，不为 "."/".."；加 \\.\pipe\ 前缀后不超过文档规定的 256 字符。
// Win32 允许除反斜杠外的任意字符，这里收紧到安全字符集，避免日志与控制台注入。
bool valid_pipe_name(const std::string& n) {
    if (n.empty() || n.size() > 247) return false;
    if (n == "." || n == "..") return false;
    for (const char c : n) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                        (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-';
        if (!ok) return false;
    }
    return true;
}

// 客户端远程目标名（--server-name）："." 表示本机；其他值只接受主机名/IPv4 字面量样式，不含反斜杠与空格。
bool valid_server_name(const std::string& h) {
    if (h == ".") return true;
    if (h.empty() || h.size() > 253) return false;
    for (const char c : h) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                        (c >= '0' && c <= '9') || c == '.' || c == '-';
        if (!ok) return false;
    }
    return h.front() != '-' && h.back() != '-';
}

Config load_config(int argc, char** argv) {
    // 1) 解析命令行：只认识本卡列出的参数；未知参数、缺值、重复或模式冲突按 E_ARG 退出 1。
    std::vector<std::pair<std::string, std::string>> cli;
    std::vector<std::string> flags;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--server" || a == "--client" || a == "--allow-remote") {
            if (std::find(flags.begin(), flags.end(), a) != flags.end()) fatal(1, "E_ARG", "duplicate flag: " + a);
            flags.push_back(a);
            continue;
        }
        const bool is_opt = a == "--config" || a == "--pipe-name" || a == "--max-frame" ||
                            a == "--server-name" || a == "--count" || a == "--payload" ||
                            a == "--timeout" || a == "--idle-timeout" || a == "--max-sessions";
        if (!is_opt) fatal(1, "E_ARG", "unknown argument: " + a);
        if (i + 1 >= argc) fatal(1, "E_ARG", "missing value for " + a);
        for (const auto& kv : cli) {
            if (kv.first == a) fatal(1, "E_ARG", "duplicate option: " + a);
        }
        cli.emplace_back(a, argv[++i]);
    }
    auto flag_set = [&](const char* name) -> bool {
        return std::find(flags.begin(), flags.end(), std::string(name)) != flags.end();
    };
    auto cli_get = [&](const std::string& name, std::string& out) -> bool {
        for (const auto& kv : cli) {
            if (kv.first == name) { out = kv.second; return true; }
        }
        return false;
    };
    auto cli_has = [&](const std::string& name) -> bool {
        for (const auto& kv : cli) {
            if (kv.first == name) return true;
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

    // 3) 读取 JSON 配置：显式路径不存在退出 1（E_ARG）；默认路径不存在跳过文件层；
    //    BOM、非 UTF-8、超过 1 MiB、语法错误、重复键、顶层非对象退出 3（E_JSON）。
    std::vector<std::pair<std::string, JsonVal>> root;
    bool have_json = false;
    const std::wstring cfg_path_w = utf8_to_wide(cfg_path);
    if (!cfg_path_w.empty() && GetFileAttributesW(cfg_path_w.c_str()) != INVALID_FILE_ATTRIBUTES) {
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
        JsonDocParser parser(raw);
        if (!parser.parse_top_object(root, perr)) fatal(3, "E_JSON", "config JSON error: " + perr);
        have_json = true;
        size_t unknown = 0;
        for (const auto& kv : root) {
            if (!is_known_config_key(kv.first)) ++unknown;
        }
        if (unknown > 0) {
            log_event("WARN", "config.unknown", 0, "unknown config fields ignored: " + std::to_string(unknown));
        }
    } else if (cfg_explicit) {
        fatal(1, "E_ARG", "config file not found: " + cfg_path);
    }

    Config cfg;

    // 字符串字段合并：命令行 > 环境变量 > JSON 字段 > 编译默认。JSON 类型不符退出 3（E_VERIFY）。
    auto pick_str = [&](const std::string& opt, const char* envname, const char* jkey, const std::string& def) -> std::string {
        std::string v;
        if (cli_get(opt, v)) return v;
        if (env_get(envname, v)) return v;
        if (have_json) {
            for (const auto& kv : root) {
                if (kv.first == jkey) {
                    if (kv.second.kind != JsonVal::STR) fatal(3, "E_VERIFY", std::string(jkey) + " must be a string");
                    if (!kv.second.s.empty()) return kv.second.s;
                }
            }
        }
        return def;
    };

    // 整数字段合并：命令行解析失败或越界退出 1（E_ARG）；环境变量解析失败或 JSON 类型不符退出 3（E_VERIFY）。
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
            for (const auto& kv : root) {
                if (kv.first == jkey) {
                    if (kv.second.kind != JsonVal::INT) fatal(3, "E_VERIFY", std::string(jkey) + " must be an integer");
                    v = kv.second.i;
                    present = true;
                }
            }
        }
        if (!present) v = def;
        if (v < lo || v > hi) fatal(1, "E_ARG", std::string(jkey) + " out of range");
        return v;
    };

    // 仅命令行使用的自检参数（不是 D02 占位符）：解析失败或越界退出 1（E_ARG）。
    auto cli_int = [&](const std::string& opt, long long def, long long lo, long long hi) -> long long {
        std::string raw;
        if (!cli_get(opt, raw)) return def;
        long long v = 0;
        if (!parse_dec(raw, v)) fatal(1, "E_ARG", "invalid value for " + opt);
        if (v < lo || v > hi) fatal(1, "E_ARG", opt + " out of range");
        return v;
    };

    // 运行模式：--server 与 --client 必须且只能选一个。
    cfg.server = flag_set("--server");
    cfg.client = flag_set("--client");
    if (cfg.server == cfg.client) fatal(1, "E_ARG", "choose exactly one of --server or --client");

    cfg.allow_remote = flag_set("--allow-remote");
    if (cfg.allow_remote && !cfg.server) fatal(1, "E_ARG", "--allow-remote is only valid with --server");

    cfg.pipe_name = pick_str("--pipe-name", "CSKF_PIPE_NAME", "pipe_name", CSKF_PIPE_NAME_DEFAULT);
    cfg.max_frame = static_cast<unsigned int>(pick_int("--max-frame", "CSKF_MAX_FRAME", "max_frame",
                                                       CSKF_MAX_FRAME_DEFAULT, 1024, 4194304));

    cfg.timeout_s = static_cast<unsigned int>(cli_int("--timeout", 10, 1, 3600));
    cfg.idle_timeout_s = static_cast<unsigned int>(cli_int("--idle-timeout", 60, 1, 86400));
    cfg.count = cli_int("--count", 1, 1, 10000);
    cfg.max_sessions = cli_int("--max-sessions", 0, 0, 1000000);

    if (cli_get("--payload", cfg.payload)) {
        if (cfg.payload.empty()) fatal(1, "E_ARG", "--payload must not be empty");
        if (cfg.payload.size() > cfg.max_frame) fatal(1, "E_ARG", "--payload exceeds max_frame");
    }
    if (cli_get("--server-name", cfg.server_name)) {
        if (!valid_server_name(cfg.server_name)) fatal(1, "E_ARG", "--server-name is not a valid host name or '.'");
    }

    // 选项与模式匹配：客户端专用的 --server-name/--count/--payload 不能给服务端；服务端专用项不能给客户端。
    if (cfg.server && (cli_has("--server-name") || cli_has("--count") || cli_has("--payload"))) {
        fatal(1, "E_ARG", "--server-name/--count/--payload are only valid with --client");
    }
    if (cfg.client && (cli_has("--max-sessions") || cli_has("--idle-timeout"))) {
        fatal(1, "E_ARG", "--max-sessions/--idle-timeout are only valid with --server");
    }

    // 4) 最终校验：必填格式或越界按 E_ARG 退出 1。
    if (!valid_pipe_name(cfg.pipe_name)) {
        fatal(1, "E_ARG", "<PIPE_NAME> must be 1-247 chars of [A-Za-z0-9._-] and not '.' or '..'");
    }

    // 记录合并结果（不含任何凭据；远程目标只记 local/remote，不回显主机名）。
    log_event("INFO", "config.loaded", 0,
              std::string("config loaded: mode=") + (cfg.server ? "server" : "client") +
                  " pipe=" + cfg.pipe_name + " max_frame=" + std::to_string(cfg.max_frame) +
                  " timeout_s=" + std::to_string(cfg.timeout_s) +
                  " idle_timeout_s=" + std::to_string(cfg.idle_timeout_s) +
                  (cfg.server ? std::string(" allow_remote=") + (cfg.allow_remote ? "yes" : "no")
                              : std::string(" target=") + (cfg.server_name == "." ? "local" : "remote")) +
                  " config_file=" + (have_json ? "yes" : "no"));
    return cfg;
}

// ---------------------------------------------------------------------------
// 六、重叠 I/O 封装：ConnectNamedPipe / ReadFile / WriteFile 带事件等待、超时与 Ctrl+C 取消
// 管道句柄都用 FILE_FLAG_OVERLAPPED 打开；等待模式仍是默认的 PIPE_WAIT（不是 PIPE_NOWAIT）。
// 超时或停止时先 CancelIoEx，再用 GetOverlappedResult(..., TRUE) 等内核收尾，保证栈上缓冲区在返回后仍有效。
// ---------------------------------------------------------------------------
enum class WaitStatus { Done, Timeout, Stopped, Failed };

WaitStatus wait_overlapped(HANDLE h, OVERLAPPED& ov, DWORD timeout_ms, DWORD& transferred, DWORD& err) {
    const ULONGLONG start = GetTickCount64();
    for (;;) {
        if (stop_requested()) {
            CancelIoEx(h, &ov);
            DWORD b = 0;
            GetOverlappedResult(h, &ov, &b, TRUE);
            transferred = b;
            err = ERROR_OPERATION_ABORTED;
            return WaitStatus::Stopped;
        }
        DWORD slice = kOvWaitSliceMs;
        if (timeout_ms != INFINITE) {
            const ULONGLONG elapsed = GetTickCount64() - start;
            if (elapsed >= timeout_ms) {
                CancelIoEx(h, &ov);
                DWORD b = 0;
                GetOverlappedResult(h, &ov, &b, TRUE);
                transferred = b;
                err = ERROR_TIMEOUT;
                return WaitStatus::Timeout;
            }
            const ULONGLONG remain = timeout_ms - elapsed;
            slice = static_cast<DWORD>(std::min<ULONGLONG>(remain, kOvWaitSliceMs));
        }
        const DWORD wr = WaitForSingleObject(ov.hEvent, slice);
        if (wr == WAIT_OBJECT_0) {
            DWORD b = 0;
            if (GetOverlappedResult(h, &ov, &b, FALSE)) {
                transferred = b;
                err = 0;
                return WaitStatus::Done;
            }
            err = GetLastError();
            transferred = b;
            return WaitStatus::Failed;
        }
        if (wr == WAIT_TIMEOUT) continue;  // 只是分片到期，回到循环头检查停止标志与总超时
        err = GetLastError();
        CancelIoEx(h, &ov);
        DWORD b = 0;
        GetOverlappedResult(h, &ov, &b, TRUE);
        transferred = b;
        return WaitStatus::Failed;
    }
}

// 发起一次重叠读或写并等待完成；字节模式下 transferred 是本次实际读写的字节数（可能小于请求长度）。
WaitStatus ov_rw(HANDLE h, bool is_write, void* buf, DWORD len, DWORD timeout_ms, DWORD& transferred, DWORD& err) {
    OVERLAPPED ov{};
    ov.hEvent = g_ov_event;
    ResetEvent(g_ov_event);
    const BOOL ok = is_write ? WriteFile(h, buf, len, nullptr, &ov) : ReadFile(h, buf, len, nullptr, &ov);
    if (ok) {
        DWORD b = 0;
        if (GetOverlappedResult(h, &ov, &b, FALSE)) {
            transferred = b;
            err = 0;
            return WaitStatus::Done;
        }
        err = GetLastError();
        transferred = b;
        return WaitStatus::Failed;
    }
    const DWORD e = GetLastError();
    if (e != ERROR_IO_PENDING) {
        err = e;
        return WaitStatus::Failed;
    }
    return wait_overlapped(h, ov, timeout_ms, transferred, err);
}

// 读满 len 字节或失败；timeout_ms 是本次调用的总截止时间（相对毫秒）。
enum class IoFail { None, Stop, Timeout, PeerClosed, Error };

bool read_exact(HANDLE h, void* dst, size_t len, DWORD timeout_ms, IoFail& fail, DWORD& winerr,
                size_t* done_out = nullptr) {
    const ULONGLONG deadline = GetTickCount64() + timeout_ms;
    uint8_t* p = static_cast<uint8_t*>(dst);
    size_t done = 0;
    while (done < len) {
        if (stop_requested()) { fail = IoFail::Stop; if (done_out) *done_out = done; return false; }
        const ULONGLONG now = GetTickCount64();
        if (now >= deadline) { fail = IoFail::Timeout; winerr = ERROR_TIMEOUT; if (done_out) *done_out = done; return false; }
        const DWORD remain = static_cast<DWORD>(std::min<ULONGLONG>(deadline - now, 0x7FFFFFFF));
        const DWORD want = static_cast<DWORD>(std::min<size_t>(len - done, kIoChunkBytes));
        DWORD got = 0;
        DWORD e = 0;
        const WaitStatus st = ov_rw(h, false, p + done, want, remain, got, e);
        if (st == WaitStatus::Stopped) { fail = IoFail::Stop; if (done_out) *done_out = done; return false; }
        if (st == WaitStatus::Timeout) { fail = IoFail::Timeout; winerr = ERROR_TIMEOUT; if (done_out) *done_out = done; return false; }
        if (st == WaitStatus::Failed) {
            winerr = e;
            if (e == ERROR_BROKEN_PIPE || e == ERROR_PIPE_NOT_CONNECTED || e == ERROR_NO_DATA) {
                fail = IoFail::PeerClosed;
            } else {
                fail = IoFail::Error;
            }
            if (done_out) *done_out = done;
            return false;
        }
        if (got == 0) { fail = IoFail::PeerClosed; winerr = ERROR_BROKEN_PIPE; if (done_out) *done_out = done; return false; }
        done += got;
    }
    if (done_out) *done_out = done;
    fail = IoFail::None;
    return true;
}

// 写满 len 字节或失败；字节模式阻塞/重叠写在一次操作内写完，这里仍按分片循环以处理大帧。
bool write_all(HANDLE h, const void* src, size_t len, DWORD timeout_ms, IoFail& fail, DWORD& winerr) {
    const ULONGLONG deadline = GetTickCount64() + timeout_ms;
    const uint8_t* p = static_cast<const uint8_t*>(src);
    size_t done = 0;
    while (done < len) {
        if (stop_requested()) { fail = IoFail::Stop; return false; }
        const ULONGLONG now = GetTickCount64();
        if (now >= deadline) { fail = IoFail::Timeout; winerr = ERROR_TIMEOUT; return false; }
        const DWORD remain = static_cast<DWORD>(std::min<ULONGLONG>(deadline - now, 0x7FFFFFFF));
        const DWORD want = static_cast<DWORD>(std::min<size_t>(len - done, kIoChunkBytes));
        DWORD sent = 0;
        DWORD e = 0;
        const WaitStatus st = ov_rw(h, true, const_cast<uint8_t*>(p + done), want, remain, sent, e);
        if (st == WaitStatus::Stopped) { fail = IoFail::Stop; return false; }
        if (st == WaitStatus::Timeout) { fail = IoFail::Timeout; winerr = ERROR_TIMEOUT; return false; }
        if (st == WaitStatus::Failed) {
            winerr = e;
            if (e == ERROR_BROKEN_PIPE || e == ERROR_PIPE_NOT_CONNECTED || e == ERROR_NO_DATA) {
                fail = IoFail::PeerClosed;
            } else {
                fail = IoFail::Error;
            }
            return false;
        }
        if (sent == 0) { fail = IoFail::Error; winerr = ERROR_WRITE_FAULT; return false; }
        done += sent;
    }
    fail = IoFail::None;
    return true;
}

// 连接等待（服务端）：重叠 ConnectNamedPipe 无限等待客户端，Ctrl+C 时在等待分片里取消。
WaitStatus connect_overlapped(HANDLE h, DWORD& err) {
    OVERLAPPED ov{};
    ov.hEvent = g_ov_event;
    ResetEvent(g_ov_event);
    const BOOL ok = ConnectNamedPipe(h, &ov);
    if (ok) { err = 0; return WaitStatus::Done; }
    const DWORD e = GetLastError();
    if (e == ERROR_PIPE_CONNECTED) { err = 0; return WaitStatus::Done; }  // 调用前客户端已连上，连接仍然有效
    if (e == ERROR_NO_DATA) { err = e; return WaitStatus::Failed; }       // 上一个客户端已关闭但未 DisconnectNamedPipe
    if (e != ERROR_IO_PENDING) { err = e; return WaitStatus::Failed; }
    DWORD bytes = 0;
    const WaitStatus st = wait_overlapped(h, ov, INFINITE, bytes, err);
    if (st == WaitStatus::Failed && err == ERROR_PIPE_CONNECTED) { err = 0; return WaitStatus::Done; }
    return st;
}

// ---------------------------------------------------------------------------
// 七、长度前缀帧收发（与 D03 第 2 节一致：4 字节大端 N + N 字节载荷，0 < N <= <MAX_FRAME>）
// ---------------------------------------------------------------------------
bool send_frame(HANDLE h, const std::string& payload, DWORD timeout_ms, IoFail& fail, DWORD& winerr) {
    const uint32_t n = static_cast<uint32_t>(payload.size());
    std::vector<uint8_t> buf(4 + payload.size());
    buf[0] = static_cast<uint8_t>((n >> 24) & 0xFF);
    buf[1] = static_cast<uint8_t>((n >> 16) & 0xFF);
    buf[2] = static_cast<uint8_t>((n >> 8) & 0xFF);
    buf[3] = static_cast<uint8_t>(n & 0xFF);
    if (!payload.empty()) std::memcpy(buf.data() + 4, payload.data(), payload.size());
    return write_all(h, buf.data(), buf.size(), timeout_ms, fail, winerr);
}

enum class RecvResult { Ok, Stop, Timeout, PeerClosed, FrameError, Error };

// partial 输出 true 表示失败前已读到半帧数据（长度前缀未完或载荷未完），按 D03 第 2.2 节丢弃半帧缓冲。
RecvResult recv_frame(HANDLE h, uint32_t max_frame, DWORD timeout_ms, std::string& payload,
                      DWORD& winerr, std::string& why, bool& partial) {
    partial = false;
    uint8_t hdr[4];
    IoFail f = IoFail::None;
    size_t got_bytes = 0;
    if (!read_exact(h, hdr, sizeof(hdr), timeout_ms, f, winerr, &got_bytes)) {
        partial = got_bytes > 0;
        switch (f) {
            case IoFail::Stop: return RecvResult::Stop;
            case IoFail::Timeout: return RecvResult::Timeout;
            case IoFail::PeerClosed: return RecvResult::PeerClosed;
            default: return RecvResult::Error;
        }
    }
    const uint32_t n = (static_cast<uint32_t>(hdr[0]) << 24) | (static_cast<uint32_t>(hdr[1]) << 16) |
                       (static_cast<uint32_t>(hdr[2]) << 8) | static_cast<uint32_t>(hdr[3]);
    // N=0 或 N>max_frame 时不分配、不读取后续载荷：D03 第 2.2 节要求丢弃半帧并断开，记 E_FRAME。
    if (n == 0) { why = "frame length N=0"; return RecvResult::FrameError; }
    if (n > max_frame) { why = "frame length N=" + std::to_string(n) + " exceeds max_frame=" + std::to_string(max_frame); return RecvResult::FrameError; }
    payload.resize(n);
    got_bytes = 0;
    if (!read_exact(h, &payload[0], n, timeout_ms, f, winerr, &got_bytes)) {
        payload.clear();
        partial = true;  // 4 字节长度前缀已读完、载荷未收齐：必为半帧
        switch (f) {
            case IoFail::Stop: return RecvResult::Stop;
            case IoFail::Timeout: return RecvResult::Timeout;
            case IoFail::PeerClosed: return RecvResult::PeerClosed;
            default: return RecvResult::Error;
        }
    }
    return RecvResult::Ok;
}

// 安全描述符（SDDL）：受保护 DACL，只给 SYSTEM、Administrators、Owner Rights 管道读写权限（0x12019B：
// FILE_READ_DATA|FILE_WRITE_DATA|FILE_READ_EA|FILE_WRITE_EA|FILE_READ_ATTRIBUTES|FILE_WRITE_ATTRIBUTES|
// READ_CONTROL|SYNCHRONIZE，不含 FILE_GENERIC_WRITE 附带的 FILE_CREATE_PIPE_INSTANCE）。
// --allow-remote 时额外把同一权限授予 Authenticated Users（AU），仅限隔离靶场。
const wchar_t* kSddlLocalOnly = L"D:P(A;;0x12019b;;;SY)(A;;0x12019b;;;BA)(A;;0x12019b;;;OW)";
const wchar_t* kSddlAllowRemote = L"D:P(A;;0x12019b;;;SY)(A;;0x12019b;;;BA)(A;;0x12019b;;;OW)(A;;0x12019b;;;AU)";

// ---------------------------------------------------------------------------
// 八、服务端：单实例循环（CreateNamedPipe 一次，之后 Connect -> 会话 -> Disconnect -> 再 Connect）
// ---------------------------------------------------------------------------
enum class SessionEnd { ClientGone, Idle, Stop, FrameErr, NetErr };

SessionEnd serve_session(HANDLE h, const Config& cfg) {
    const DWORD io_timeout_ms = cfg.idle_timeout_s * 1000;
    for (;;) {
        std::string payload;
        DWORD winerr = 0;
        std::string why;
        const ULONGLONG t0 = GetTickCount64();
        bool partial = false;
        const RecvResult rr = recv_frame(h, cfg.max_frame, io_timeout_ms, payload, winerr, why, partial);
        if (rr == RecvResult::Stop) return SessionEnd::Stop;
        if (rr == RecvResult::PeerClosed) {
            if (partial) {
                // 对端在帧中途关闭：丢弃半帧，按 D03 记 E_NET。
                log_event("ERROR", "frame.incomplete", 2, "peer closed in the middle of a frame", "E_NET: half frame");
                return SessionEnd::NetErr;
            }
            log_event("INFO", "pipe.disconnect", 0, "client closed the pipe");
            return SessionEnd::ClientGone;
        }
        if (rr == RecvResult::Timeout) {
            log_event("WARN", "pipe.idle", 0,
                      partial ? "half frame abandoned: idle timeout" : "no frame within idle timeout; disconnecting client",
                      "E_TIMEOUT: idle", -1, static_cast<long long>(GetTickCount64() - t0));
            return SessionEnd::Idle;
        }
        if (rr == RecvResult::FrameError) {
            log_event("ERROR", "frame.invalid", 3, "invalid frame rejected: " + why, "E_FRAME: " + why);
            return SessionEnd::FrameErr;
        }
        if (rr == RecvResult::Error) {
            log_event("ERROR", "pipe.error", 2, "read frame failed", "E_NET: winerr " + std::to_string(winerr));
            return SessionEnd::NetErr;
        }
        const long long recv_ms = static_cast<long long>(GetTickCount64() - t0);
        log_event("INFO", "frame.recv", 0, "frame received", "", static_cast<long long>(payload.size()), recv_ms);
        log_event("DEBUG", "frame.recv.hex", 0, "first bytes: " + payload_prefix_hex(payload), "",
                  static_cast<long long>(payload.size()));

        // 回显：原样发回同一帧；换成 D03 信封处理时，只替换这一段的载荷生成逻辑。
        IoFail f = IoFail::None;
        DWORD werr = 0;
        const ULONGLONG t1 = GetTickCount64();
        if (!send_frame(h, payload, io_timeout_ms, f, werr)) {
            if (f == IoFail::Stop) return SessionEnd::Stop;
            if (f == IoFail::Timeout) {
                log_event("WARN", "pipe.idle", 0, "write timed out; disconnecting client", "E_TIMEOUT: write", -1,
                          static_cast<long long>(GetTickCount64() - t1));
                return SessionEnd::Idle;
            }
            log_event("ERROR", "frame.send", 2, "echo frame failed", "E_NET: winerr " + std::to_string(werr));
            return SessionEnd::NetErr;
        }
        log_event("DEBUG", "frame.echo", 0, "echo frame sent", "", static_cast<long long>(payload.size()),
                  static_cast<long long>(GetTickCount64() - t1));
    }
}

int run_server(const Config& cfg) {
    // 1) 构造安全描述符：默认只允许本机 SYSTEM/Administrators/对象所有者；--allow-remote 才加入 Authenticated Users。
    const wchar_t* sddl = cfg.allow_remote ? kSddlAllowRemote : kSddlLocalOnly;
    PSECURITY_DESCRIPTOR sd = nullptr;
    if (!ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, SDDL_REVISION_1, &sd, nullptr)) {
        const DWORD e = GetLastError();
        fatal(4, "E_PERM", "ConvertStringSecurityDescriptorToSecurityDescriptorW failed: winerr " + std::to_string(e));
    }
    SECURITY_ATTRIBUTES sa{};
    sa.nLength = sizeof(sa);
    sa.lpSecurityDescriptor = sd;
    sa.bInheritHandle = FALSE;  // 管道句柄不继承给子进程

    // 2) 管道模式：
    //    dwOpenMode = PIPE_ACCESS_DUPLEX（双向）| FILE_FLAG_OVERLAPPED（可超时/可取消）|
    //                 FILE_FLAG_FIRST_PIPE_INSTANCE（同名管道已存在时直接 ERROR_ACCESS_DENIED）。
    //    dwPipeMode = PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT（字节流 + 默认阻塞等待模式）|
    //                 PIPE_REJECT_REMOTE_CLIENTS（默认拒绝远程 SMB 连接）或 PIPE_ACCEPT_REMOTE_CLIENTS（--allow-remote）。
    //                 注意远程客户端模式属于 dwPipeMode 而不是 dwOpenMode；放到 dwOpenMode 会得到 ERROR_INVALID_PARAMETER。
    //                 帧边界由 4 字节长度前缀自己维护，不依赖消息模式。
    //    nMaxInstances=1：单实例，同一时刻只服务一个客户端；第二个客户端 CreateFile 会得到 ERROR_PIPE_BUSY。
    //    nOutBufferSize/nInBufferSize=64 KiB：内核缓冲；大帧由多次 ReadFile/WriteFile 拼齐。
    //    nDefaultTimeOut=5000ms：客户端用 NMPWAIT_USE_DEFAULT_WAIT 时的默认等待。
    const DWORD open_mode = PIPE_ACCESS_DUPLEX | FILE_FLAG_OVERLAPPED | FILE_FLAG_FIRST_PIPE_INSTANCE;
    const DWORD pipe_mode = PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT |
                            (cfg.allow_remote ? PIPE_ACCEPT_REMOTE_CLIENTS : PIPE_REJECT_REMOTE_CLIENTS);
    const std::wstring full_name = L"\\\\.\\pipe\\" + utf8_to_wide(cfg.pipe_name);
    SetLastError(0);
    HANDLE h = CreateNamedPipeW(full_name.c_str(), open_mode, pipe_mode, 1, kPipeBufferSize, kPipeBufferSize,
                                kDefaultPipeTimeoutMs, &sa);
    const DWORD create_err = GetLastError();
    LocalFree(sd);
    if (h == INVALID_HANDLE_VALUE) {
        if (create_err == ERROR_ACCESS_DENIED) {
            fatal(4, "E_PERM", "CreateNamedPipe failed: name already in use or access denied (winerr " +
                                   std::to_string(create_err) + ")");
        }
        if (create_err == ERROR_INVALID_PARAMETER) {
            fatal(1, "E_ARG", "CreateNamedPipe rejected parameters (winerr " + std::to_string(create_err) + ")");
        }
        fatal(2, "E_NET", "CreateNamedPipe failed (winerr " + std::to_string(create_err) + ")");
    }
    log_event("INFO", "pipe.create", 0,
              std::string("named pipe created: \\\\.\\pipe\\") + cfg.pipe_name +
                  " instances=1 byte_mode=yes remote=" + (cfg.allow_remote ? "accept" : "reject"));

    long long sessions = 0;
    int exit_code = 0;
    while (!stop_requested()) {
        if (cfg.max_sessions > 0 && sessions >= cfg.max_sessions) break;

        // 3) 等待客户端连接：单实例复用同一个句柄，先 ConnectNamedPipe 再进入会话循环。
        DWORD cerr = 0;
        const WaitStatus cs = connect_overlapped(h, cerr);
        if (cs == WaitStatus::Stopped) break;
        if (cs == WaitStatus::Failed) {
            if (cerr == ERROR_NO_DATA) {
                // 上一个客户端已关闭但连接尚未断开：先 DisconnectNamedPipe 再重新等待。
                DisconnectNamedPipe(h);
                continue;
            }
            log_event("ERROR", "pipe.error", 2, "ConnectNamedPipe failed", "E_NET: winerr " + std::to_string(cerr));
            exit_code = 2;
            break;
        }
        log_event("INFO", "pipe.connect", 0, "client connected");

        // 4) 会话循环：逐帧读入并回显，直到客户端关闭、空闲超时或收到停止信号。
        const ULONGLONG t0 = GetTickCount64();
        const SessionEnd se = serve_session(h, cfg);

        // 5) 结束本次会话：直接 DisconnectNamedPipe（不调用可能无限等待对端读完的 FlushFileBuffers），
        //    句柄保留给下一个客户端复用；peer 已断开时 DisconnectNamedPipe 可能返回 ERROR_PIPE_NOT_CONNECTED，可忽略。
        if (!DisconnectNamedPipe(h)) {
            const DWORD de = GetLastError();
            if (de != ERROR_PIPE_NOT_CONNECTED && de != ERROR_INVALID_HANDLE) {
                log_event("WARN", "pipe.disconnect", 0, "DisconnectNamedPipe failed", "E_NET: winerr " + std::to_string(de));
            }
        }
        if (se == SessionEnd::Stop) break;
        if (se == SessionEnd::ClientGone) {
            ++sessions;
            log_event("INFO", "pipe.session.end", 0, "session ended", "", -1,
                      static_cast<long long>(GetTickCount64() - t0));
            continue;
        }
        if (se == SessionEnd::Idle) {
            ++sessions;
            log_event("WARN", "pipe.session.end", 0, "session ended by idle timeout", "", -1,
                      static_cast<long long>(GetTickCount64() - t0));
            continue;
        }
        if (se == SessionEnd::FrameErr) {
            exit_code = 3;
            break;
        }
        exit_code = 2;
        break;
    }

    CloseHandle(h);
    log_event("INFO", "pipe.stop", exit_code, exit_code == 0 ? "server stopped" : "server stopped with error",
              exit_code == 0 ? "" : (exit_code == 3 ? "E_FRAME" : "E_NET"));
    return exit_code;
}

// ---------------------------------------------------------------------------
// 九、客户端：重试连接（ERROR_PIPE_BUSY 用 WaitNamedPipe）、超时、发送并校验回显
// ---------------------------------------------------------------------------
std::wstring client_pipe_path(const Config& cfg) {
    if (cfg.server_name == ".") {
        // 本机：\\.\pipe\<PIPE_NAME>
        return L"\\\\.\\pipe\\" + utf8_to_wide(cfg.pipe_name);
    }
    // 远程 SMB：\\<server_name>\pipe\<PIPE_NAME>（需服务端 --allow-remote、SMB 445/139 可达与网络登录权限）
    return L"\\\\" + utf8_to_wide(cfg.server_name) + L"\\pipe\\" + utf8_to_wide(cfg.pipe_name);
}

bool is_remote_net_error(DWORD e) {
    switch (e) {
        case ERROR_BAD_NETPATH:
        case ERROR_BAD_NET_NAME:
        case ERROR_NETWORK_UNREACHABLE:
        case ERROR_HOST_UNREACHABLE:
        case ERROR_NETNAME_DELETED:
        case ERROR_UNEXP_NET_ERR:
        case ERROR_NETWORK_BUSY:
        case ERROR_SEM_TIMEOUT:
            return true;
        default:
            return false;
    }
}

HANDLE connect_client(const Config& cfg) {
    const std::wstring path = client_pipe_path(cfg);
    const ULONGLONG deadline = GetTickCount64() + static_cast<ULONGLONG>(cfg.timeout_s) * 1000;
    DWORD last_err = 0;
    int attempt = 0;
    for (;;) {
        if (stop_requested()) return INVALID_HANDLE_VALUE;
        // OPEN_EXISTING 只连接已存在的实例；客户端默认是字节读模式与阻塞等待模式，这里加 FILE_FLAG_OVERLAPPED 以便超时。
        HANDLE h = CreateFileW(path.c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING,
                               FILE_FLAG_OVERLAPPED, nullptr);
        if (h != INVALID_HANDLE_VALUE) {
            log_event("INFO", "pipe.connect", 0,
                      std::string("connected to ") + (cfg.server_name == "." ? "local pipe" : "remote pipe") +
                          " after attempts=" + std::to_string(attempt + 1));
            return h;
        }
        last_err = GetLastError();
        if (last_err == ERROR_ACCESS_DENIED) {
            fatal(4, "E_PERM", "pipe access denied (ACL or anonymous logon rejected): winerr " + std::to_string(last_err));
        }
        const ULONGLONG now = GetTickCount64();
        if (now >= deadline) break;
        const DWORD remain = static_cast<DWORD>(std::min<ULONGLONG>(deadline - now, 0x7FFFFFFF));

        if (last_err == ERROR_PIPE_BUSY) {
            // 所有实例都已连接：WaitNamedPipeW 等待某个实例回到监听状态；显式传毫秒，不用 NMPWAIT_WAIT_FOREVER。
            log_event("WARN", "pipe.busy", 0, "pipe busy: waiting for a free instance", "E_TIMEOUT: ERROR_PIPE_BUSY");
            const DWORD wait_ms = static_cast<DWORD>(std::min<ULONGLONG>(kClientBusyWaitMs, remain));
            if (!WaitNamedPipeW(path.c_str(), wait_ms)) {
                const DWORD we = GetLastError();
                if (we != ERROR_SEM_TIMEOUT) last_err = we;  // 例如 ERROR_FILE_NOT_FOUND：服务端已退出
            }
            continue;
        }
        if (last_err == ERROR_FILE_NOT_FOUND || is_remote_net_error(last_err)) {
            // 管道尚未创建，或远程 SMB 路径暂时不可达：按 200ms 起、上限 2s 的退避重试到总超时。
            ++attempt;
            const long long delay = std::min<long long>(client_backoff_ms(attempt), static_cast<long long>(remain));
            if (delay <= 0) break;
            log_event("DEBUG", "pipe.retry", 0,
                      "pipe not available, retry in " + std::to_string(delay) + " ms",
                      "E_NET: winerr " + std::to_string(last_err));
            sleep_interruptible(delay);
            continue;
        }
        // 其他错误（路径非法、网络提供程序错误等）不无意义重试，直接按 E_NET 退出。
        break;
    }
    if (stop_requested()) return INVALID_HANDLE_VALUE;

    // 总超时或用尽重试：区分“一直忙”和“从未出现/不可达”，分别给 E_TIMEOUT 与 E_NET。
    if (last_err == ERROR_PIPE_BUSY) {
        fatal(2, "E_TIMEOUT", "pipe stayed busy until timeout (winerr " + std::to_string(last_err) + ")");
    }
    fatal(2, "E_NET", "pipe not available before timeout (winerr " + std::to_string(last_err) + ")");
}

std::string expand_payload(const std::string& tmpl, long long seq) {
    static const std::string kTok = "{seq}";
    std::string out;
    out.reserve(tmpl.size() + 8);
    size_t pos = 0;
    for (;;) {
        const size_t hit = tmpl.find(kTok, pos);
        if (hit == std::string::npos) {
            out.append(tmpl, pos, std::string::npos);
            break;
        }
        out.append(tmpl, pos, hit - pos);
        out += std::to_string(seq);
        pos = hit + kTok.size();
    }
    return out;
}

int run_client(const Config& cfg) {
    HANDLE h = connect_client(cfg);
    if (h == INVALID_HANDLE_VALUE) {
        // 只在 Ctrl+C 停止时走到这里：按正常停止退出 0。
        log_event("INFO", "pipe.stop", 0, "client stopped before connect");
        return 0;
    }
    const DWORD io_timeout_ms = cfg.timeout_s * 1000;
    int exit_code = 0;
    long long sent_ok = 0;
    for (long long i = 0; i < cfg.count && !stop_requested(); ++i) {
        const std::string payload = expand_payload(cfg.payload, i);
        if (payload.empty()) fatal(1, "E_ARG", "expanded payload is empty");
        if (payload.size() > cfg.max_frame) {
            CloseHandle(h);
            fatal(3, "E_FRAME", "payload of " + std::to_string(payload.size()) + " bytes exceeds max_frame");
        }
        IoFail f = IoFail::None;
        DWORD werr = 0;
        const ULONGLONG t0 = GetTickCount64();
        if (!send_frame(h, payload, io_timeout_ms, f, werr)) {
            if (f == IoFail::Stop) break;  // 停止标志置位：先跳出，由循环外统一 CloseHandle
            CloseHandle(h);
            if (f == IoFail::Timeout) fatal(2, "E_TIMEOUT", "writing frame timed out");
            fatal(2, "E_NET", "writing frame failed (winerr " + std::to_string(werr) + ")");
        }
        log_event("DEBUG", "frame.send", 0, "request frame sent", "", static_cast<long long>(payload.size()),
                  static_cast<long long>(GetTickCount64() - t0));

        std::string reply;
        DWORD rerr = 0;
        std::string why;
        const ULONGLONG t1 = GetTickCount64();
        bool partial = false;
        const RecvResult rr = recv_frame(h, cfg.max_frame, io_timeout_ms, reply, rerr, why, partial);
        if (rr == RecvResult::Stop) break;
        if (rr == RecvResult::Timeout) {
            CloseHandle(h);
            fatal(2, "E_TIMEOUT", partial ? "reply timed out in the middle of a frame" : "waiting for echo reply timed out");
        }
        if (rr == RecvResult::PeerClosed) {
            CloseHandle(h);
            fatal(2, "E_NET", partial ? "server closed the pipe in the middle of a reply frame"
                                      : "server closed the pipe before reply");
        }
        if (rr == RecvResult::FrameError) {
            CloseHandle(h);
            fatal(3, "E_FRAME", "invalid reply frame: " + why);
        }
        if (rr == RecvResult::Error) {
            CloseHandle(h);
            fatal(2, "E_NET", "reading reply failed (winerr " + std::to_string(rerr) + ")");
        }
        if (reply != payload) {
            // 回显校验失败说明帧边界、字节序或对端实现不一致；按 D02 校验失败退出 3。
            CloseHandle(h);
            fatal(3, "E_VERIFY", "echo reply mismatch: sent " + std::to_string(payload.size()) +
                                     " bytes, got " + std::to_string(reply.size()) + " bytes");
        }
        ++sent_ok;
        log_event("INFO", "frame.reply", 0, "echo reply verified", "", static_cast<long long>(reply.size()),
                  static_cast<long long>(GetTickCount64() - t1));
    }
    CloseHandle(h);
    if (!stop_requested()) {
        log_event("INFO", "pipe.stop", 0, "client finished frames=" + std::to_string(sent_ok));
    } else {
        log_event("INFO", "pipe.stop", 0, "client stopped by signal");
    }
    return exit_code;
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
    g_ov_event = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!g_ov_event) {
        log_event("ERROR", "fatal", 2, "CreateEventW failed", "E_INTERNAL: winerr " + std::to_string(GetLastError()));
        return 2;
    }
    int rc = 2;
    try {
        const Config cfg = load_config(argc, argv);
        rc = cfg.server ? run_server(cfg) : run_client(cfg);
    } catch (const Fatal& f) {
        log_event("ERROR", "fatal", f.code, f.msg, f.err);
        rc = f.code;
    } catch (const std::exception& e) {
        log_event("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL");
        rc = 2;
    }
    CloseHandle(g_ov_event);
    g_ov_event = nullptr;
    return rc;
}
```
条件：仅在已授权隔离靶场或本机回环、自有进程之间运行；默认管道 `\\.\pipe\cskf-lab-pipe` 只允许本机 SYSTEM、Administrators 与对象所有者访问并带 `PIPE_REJECT_REMOTE_CLIENTS`，不需要管理员权限，但同一管道名同时只能有一个服务端；`--allow-remote` 仅限隔离靶场并在实验后立即撤销。
检测/噪声：本机回环时只在创建与连接管道的瞬间产生 Sysmon 17/18（若已配置采集）与高频 JSONL 日志；远程实验会在服务端主机产生 SMB 445 连接、4624 `LogonType 3` 网络登录与 5140 `IPC$` 共享访问，观测点见「对应检测观测」。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 命名管道P2P.cpp advapi32.lib kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 本机工具命令提示符；Windows SDK 10.0.22621；源码内也有 `#pragma comment(lib, "advapi32.lib")` 与 `kernel32.lib`，输出 `命名管道P2P.exe`，编译产物不提交）。

静态检查与验证说明：本机 PATH 中没有 MSVC `cl`，**未用 `cl` 编译**；改用 MinGW-w64 `g++ 16.1.0` 以 `g++ -std=c++17 -Wall -Wextra -O2 -o namedpipe.exe namedpipe.cpp -ladvapi32` 做语法与链接检查通过（只有 `#pragma comment(lib, ...)` 被忽略的告警，MinGW 不按该 pragma 链接，因此显式加 `-ladvapi32`，`kernel32` 由 MinGW 默认链接），并在系统临时目录用 Python 驱动做本机回环自测：服务端与客户端在字节模式下各完成 1 帧回显并退出 0、连续两客户端顺序会话各退出 0、`--payload` 的 `{seq}` 逐帧展开、24 KiB 级大载荷跨多次读写回显、JSON 配置与环境变量 `CSKF_PIPE_NAME` 生效、未知配置字段记 `config.unknown`、缺失显式配置退出 1、坏 JSON 与类型不符退出 3、无服务端时退避后约 2 s 退出 2（`E_NET`）、用 ctypes 占住唯一实例时客户端经 `WaitNamedPipe` 等待至超时退出 2（`E_TIMEOUT`，带 `pipe.busy`）、重复启动同名服务端退出 4（`E_PERM`）、长度 `N=0` 与 `N>max_frame` 的畸形帧使服务端退出 3（`E_FRAME`）、Ctrl+Break 后约 0.04 s 内退出 0 并写 `pipe.stop`、日志每行为合法 JSON 且字段齐全。临时文件已删除，未入库。**未在隔离靶场做跨主机 SMB 远程实测**，证据状态为「文档核对」。

隔离靶场运行示例（Bash；占位符换成本机靶场值）：先起服务端 `./命名管道P2P.exe --server --pipe-name cskf-lab-pipe --max-sessions 2 2>server.jsonl`，再在两个不同终端各执行一次 `./命名管道P2P.exe --client --pipe-name cskf-lab-pipe --count 2 2>client1.jsonl`（第二个客户端换 `client2.jsonl`）；服务端顺序完成两次会话后退出 0，客户端各看到 2 条 `frame.reply` 并退出 0。远程回环实验（仅隔离靶场）：服务端加 `--allow-remote`，客户端执行 `./命名管道P2P.exe --client --server-name <SERVER_NAME> --pipe-name cskf-lab-pipe 2>client.jsonl`，其中 `<SERVER_NAME>` 是靶场目标机的占位名，不写进源码与提交记录。

## 预期行为与失败分支

正常链路（服务端）：加载配置并记 `config.loaded` → 构造 SDDL 安全描述符并建管道（`pipe.create`）→ `ConnectNamedPipe` 等到客户端（`pipe.connect`）→ 每收到一帧记 `frame.recv`（DEBUG 另记 `frame.recv.hex`）→ 原样回显（DEBUG `frame.echo`）→ 客户端关闭管道时记 `pipe.disconnect` 与 `pipe.session.end` → `DisconnectNamedPipe` 后回到 `ConnectNamedPipe`；达到 `--max-sessions` 或 Ctrl+C 后 `CloseHandle` 并记 `pipe.stop`，退出 0。正常链路（客户端）：加载配置（`config.loaded`）→ 连接管道（`pipe.connect`，记录尝试次数）→ 逐帧发送（DEBUG `frame.send`）→ 读回回显并逐字节比对（`frame.reply`）→ 全部帧完成后 `CloseHandle` 并记 `pipe.stop`，退出 0。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 未知命令行参数、选项缺值、重复选项或重复开关、`--server` 与 `--client` 同时给出或都未给出、选项与模式不符（服务端配 `--payload`/`--count`/`--server-name`，客户端配 `--max-sessions`/`--idle-timeout`，`--allow-remote` 配 `--client`） | 立即退出 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config` 或 `CSKF_CONFIG` 路径不存在、不可读 | 立即退出 | 1 | `E_ARG` |
| 配置文件带 UTF-8 BOM、非合法 UTF-8、超过 1 MiB、JSON 语法错误、重复键、顶层不是对象 | 立即退出 | 3 | `E_JSON` |
| JSON 字段类型不符（如 `pipe_name` 写成数字、`max_frame` 写成字符串）、`CSKF_MAX_FRAME` 不是十进制整数 | 立即退出 | 3 | `E_VERIFY` |
| 配置中出现白名单之外的字段 | 记 WARN 后忽略，继续运行 | — | `config.unknown` |
| `<PIPE_NAME>` 为空、超过 247 字符、含 `[A-Za-z0-9._-]` 之外字符或是 `.`/`..`；`--max-frame` 越界；`--server-name` 含非法字符；数值参数越界或非十进制 | 立即退出 | 1 | `E_ARG` |
| 服务端创建管道时同名实例已存在（`FILE_FLAG_FIRST_PIPE_INSTANCE` 触发 `ERROR_ACCESS_DENIED`）或安全描述符被拒 | 立即退出 | 4 | `E_PERM` |
| 服务端 `CreateNamedPipeW` 返回 `ERROR_INVALID_PARAMETER`（参数被系统拒绝，例如 `PIPE_REJECT_REMOTE_CLIENTS` 未放在 `dwPipeMode`） | 立即退出 | 1 | `E_ARG` |
| 服务端 `ConnectNamedPipe` 返回 `ERROR_PIPE_CONNECTED`（调用前客户端已连上） | 视为连接成功，进入会话 | — | `pipe.connect` |
| 服务端 `ConnectNamedPipe` 返回 `ERROR_NO_DATA`（上一个客户端已关闭但连接未断开） | 调用 `DisconnectNamedPipe` 后重新等待，不退出 | — | 无 |
| 服务端等待连接或读写时 Ctrl+C / Ctrl+Break | 等待分片（≤100ms）内发现停止标志，`CancelIoEx` 回收重叠 I/O，`CloseHandle` | 0 | `pipe.stop` |
| 服务端会话内超过 `--idle-timeout` 秒未收齐一帧，或回显写超时 | `DisconnectNamedPipe` 断开当前会话，继续等待下一个客户端 | — | WARN `pipe.idle`、`pipe.session.end` |
| 服务端读到长度前缀 `N=0` 或 `N>max_frame` | 不读取、不回显载荷，断开连接后退出 | 3 | `E_FRAME`（`frame.invalid`、`pipe.stop`） |
| 服务端读帧时对端关闭（`ERROR_BROKEN_PIPE`、`ERROR_PIPE_NOT_CONNECTED`、`ERROR_NO_DATA` 或读到 0 字节）且不在半帧中 | 正常会话结束，继续等待下一个客户端；若对方已断开，`DisconnectNamedPipe` 的 `ERROR_PIPE_NOT_CONNECTED` 被忽略 | — | `pipe.disconnect`、`pipe.session.end` |
| 服务端读帧时对端在帧中途关闭（已读部分长度前缀或部分载荷） | 丢弃半帧缓冲（D03 第 2.2 节），断开后退出 | 2 | `E_NET`（`frame.incomplete`） |
| 服务端读帧或回显出现其他错误 | 断开后退出 | 2 | `E_NET`（`pipe.error`、`frame.send`） |
| 服务端达到 `--max-sessions N` | 关闭句柄后退出 | 0 | `pipe.stop` |
| 客户端管道不存在（`ERROR_FILE_NOT_FOUND`，服务端尚未启动或已退出） | 200ms 起、按 2 的幂递增、上限 2s 的退避重试直到 `--timeout` 总超时；仍不可用退出 | 2 | `E_NET`（`pipe.retry`） |
| 客户端实例全部被占用（`ERROR_PIPE_BUSY`，服务端正在服务其他客户端或实例被他人占住） | 记 WARN 后用 `WaitNamedPipeW` 每次最多等 1s，循环到总超时；仍忙退出 | 2 | `E_TIMEOUT`（`pipe.busy`） |
| 客户端 `WaitNamedPipeW` 等待超时（`ERROR_SEM_TIMEOUT`）或远程网络错误（`ERROR_BAD_NETPATH`、`ERROR_BAD_NET_NAME`、`ERROR_NETWORK_UNREACHABLE`、`ERROR_HOST_UNREACHABLE`、`ERROR_NETNAME_DELETED`、`ERROR_UNEXP_NET_ERR`、`ERROR_NETWORK_BUSY`、`ERROR_SEM_TIMEOUT`） | 同退避重试直到总超时；仍不可用退出 | 2 | `E_NET` |
| 客户端 `CreateFileW` 返回 `ERROR_ACCESS_DENIED`（DACL 不含当前用户、匿名/Guest 被拒、远程未 `--allow-remote` 或网络登录不被允许） | 不重试，立即退出 | 4 | `E_PERM` |
| 客户端 `CreateFileW` 返回其他错误（如 `--server-name` 填 `127.0.0.1` 时重定向器返回 `ERROR_INVALID_PARAMETER` 87） | 不做重试，立即退出 | 2 | `E_NET` |
| 客户端连接成功 | 进入逐帧发送与回显校验 | — | `pipe.connect` |
| 客户端展开后的载荷为空（`--payload` 含 `{seq}` 展开后仍为空） | 立即退出 | 1 | `E_ARG` |
| 客户端发送前发现载荷超过 `<MAX_FRAME>`（如 `{seq}` 展开后变长） | 关闭句柄后退出 | 3 | `E_FRAME` |
| 客户端写帧超时，或等待回显超过 `--timeout` 秒（含回显帧读到一半） | 关闭句柄后退出 | 2 | `E_TIMEOUT` |
| 客户端写帧失败或等待回显时服务端关闭管道（含回显帧读到一半） | 关闭句柄后退出 | 2 | `E_NET` |
| 客户端收到的回显帧 `N=0` 或 `N>max_frame` | 关闭句柄后退出 | 3 | `E_FRAME` |
| 客户端回显内容与发送载荷不一致（字节数或内容不同） | 关闭句柄后退出 | 3 | `E_VERIFY` |
| 客户端发送或接收中 Ctrl+C / Ctrl+Break | 等待分片内发现停止标志，`CancelIoEx` 回收后关闭句柄 | 0 | `pipe.stop` |

保留的差异与边界（按 D03 第 8.3 节写明，不自行新增字段）：

- 帧格式与 D03 第 2 节及第 4.2 节命名管道默认的 `length-prefix` 完全一致（4 字节大端 `N` 加 `N` 字节载荷，`0 < N <= <MAX_FRAME>`）；但本卡默认载荷是演示 JSON，不是 D03 信封，服务端只回显、不解析 JSON、不校验 `v/type/sid/tid/seq/total/enc/ts`，也不处理分片。要让通道承载 D03 信封，客户端用 `--payload` 传入信封 JSON（服务端仍只回显），或在接入时把 `serve_session()` 中的回显段换成信封解析与应答逻辑，帧收发函数不必改动。畸形帧只做长度判定（`N=0` 或 `N>max_frame` 记 `E_FRAME` 并断开）；对端中途关闭的半帧按 `E_NET` 计并丢弃缓冲；这类帧错误不走 D03 的 `error` 信封。
- 不实现 D04 的任何端点与 HTTP，不做注册、会话租约、鉴权或任务队列；访问控制完全依赖管道 DACL 与（远程时的）SMB 网络登录；日志 `session_id`/`task_id` 固定为空串，因为本卡没有会话层。
- 单实例、单线程、顺序服务：`nMaxInstances=1` 加 `FILE_FLAG_FIRST_PIPE_INSTANCE`，同一时刻只服务一个客户端，不并发、不多线程、不排队；客户端发送一帧后等一帧回显（停等），`--count` 仅用于自检。多实例策略（每实例一线程、重叠 I/O 或完成例程）见文档 Named Pipe Instances，留给需要并发的卡。
- `--payload` 中的 `{seq}` 逐帧替换是本卡自检用的载荷模板，不属于 D02 占位符，也不属于 D03 字段；不传 `--payload` 时默认 `{"demo":"named-pipe","seq":{seq}}`。
- 不调用 `ImpersonateNamedPipeClient`/`RevertToSelf`：服务端不以客户端身份执行任何操作，管道 ACL 就按服务端进程身份检查；需要以客户端身份访问资源或做客户端身份识别的场景留给后续卡（文档要求模拟失败时检查返回值，否则会以调用方自身上下文继续执行）。
- 不在应用层加密、签名或认证载荷；远程段是否加密或强制签名取决于靶场 SMB 配置，不能用本卡作为生产安全通道。
- `--server-name` 只接受 `.` 或由 `[A-Za-z0-9.-]` 组成、长度不超过 253、首尾不是 `-` 的主机名；不接受 UNC 前缀、反斜杠、带端口写法或 IPv6 字面量（含 `:` 被拒）。该写法也放行 IPv4 字面量样式的字符串，但本机验证把 `--server-name` 填成 `127.0.0.1` 时远程重定向器返回 `ERROR_INVALID_PARAMETER`（87），程序按“其他错误不重试”处理，不等待总超时即退出 2（`E_NET`）；远程实验应填目标机主机名而不是回环地址。
- `--allow-remote` 会把管道权限授予 Authenticated Users（`AU`），范围偏大，只用于隔离靶场；默认模式既不含 `AU` 也不接受远程客户端，本机回环不受影响。
- 未使用 `FILE_FLAG_WRITE_THROUGH`、`PIPE_TYPE_MESSAGE`、`SetNamedPipeHandleState`、`FlushFileBuffers`；会话结束直接 `DisconnectNamedPipe`，避免对端不读取时在 `FlushFileBuffers` 上无限等待。`nDefaultTimeOut=5000ms` 只影响使用 `NMPWAIT_USE_DEFAULT_WAIT` 的客户端，本卡客户端每次给 `WaitNamedPipeW` 显式传毫秒数，不依赖这个默认值。
- 文档参数表把 `PIPE_REJECT_REMOTE_CLIENTS`/`PIPE_ACCEPT_REMOTE_CLIENTS` 列在 `dwPipeMode` 下；本机验证（Windows 10 19045）把它们放进 `dwOpenMode` 时 `CreateNamedPipeW` 返回 `ERROR_INVALID_PARAMETER`，放进 `dwPipeMode` 正常，源码注释里也写明这一陷阱。

## 对应检测观测

以下为写卡时按官方文档与库内检测资料整理的观测点；本卡未在真实网络或 EDR 下采集，具体事件字段与命中条件需在隔离靶场按 D15/D16 核对后回填。

- Sysmon 17/18（PipeEvent）：日志通道为 `Applications and Services Logs → Microsoft → Windows → Sysmon → Operational`，时间戳为 UTC。文档说明事件 17 在命名管道服务端对象创建时生成（第三方 Sysmon Community Guide 记录 `EventType=CreatePipe`，字段 `RuleName`、`EventType`、`UtcTime`、`ProcessGuid`、`ProcessId`、`PipeName`、`Image`），事件 18 在客户端连接管道时生成（`EventType=ConnectPipe`，字段同上，`ProcessId`/`Image` 是发起连接的进程）。对应到本卡：服务端主机（本机时同一台）在 `CreateNamedPipeW` 成功时出现 17，`PipeName` 形如 `\cskf-lab-pipe`（Sysmon 的 `PipeName` 不带 `\\.\pipe\` 前缀，以实际采集为准）；客户端发起 `CreateFileW`/`WaitNamedPipeW` 连接时在客户端主机出现 18。本卡管道名来自 `<PIPE_NAME>`，默认 `cskf-lab-pipe` 并非真实工具的固定特征，应把 `PipeName`、`Image`、`ProcessGuid` 与同机 Sysmon 1（ProcessCreate，`CommandLine` 可见 `--server`/`--client`/`--pipe-name`/`--server-name`/`--allow-remote`）关联；远程时 `PipeName` 仍只是管道名，跨主机关联要靠 4624/5140 与 445 流量。
- 网络登录与共享访问（仅远程 SMB）：服务端主机 Security 日志 4624 `LogonType 3`（Network 登录，字段 `SubjectUserName`、`TargetUserName`、`IpAddress`、`IpPort`、`AuthenticationPackageName`、`LogonProcessName`，Kerberos 登录通常没有工作站名与 TCP/IP 明细，NTLM 通常不带工作站名）；同一会话首次访问 IPC$ 共享时出现 5140（`Audit File Share`，`ObjectType=File`，`ShareName` 为 `\\<SERVER_NAME>\IPC$`，`ShareLocalPath` 可为空，`AccessMask=0x1`，`SubjectLogonId` 与 4624 对应，每会话只记一次）；认证失败看 4625 `LogonType 3`，被拒的匿名/Guest 尝试同样落在这里。可辅以 Sysmon 3（NetworkConnect，默认禁用，需按 445 端口选择性开启）看客户端进程到服务端 445 的连接，以及防火墙 5156（若开启筛选平台日志）。SMB 签名被降级或不满足时，Windows 11 24H2/Server 2025 的 SMB 客户端与服务器审计（`Microsoft-Windows-SMBClient/Audit` 31998/31999、`Microsoft-Windows-SMBServer/Audit` 3021/3022）可作旁证，是否启用取决于靶场策略。
- 进程侧：Sysmon 1（ProcessCreate）记录 `命名管道P2P.exe` 的 `Image`、`CommandLine`、`User`、`ParentImage`；Sysmon 7（ImageLoad）只有系统 DLL（`kernel32.dll`、`advapi32.dll`、`ucrtbase.dll` 等），无独特加载特征；程序不写盘，Sysmon 11 仅在放置可执行文件、配置文件或重定向日志时出现。命令行的 `--allow-remote` 是关键的高危参数，可与 17/18 及 4624/5140 同时命中时优先排查。
- 管道命名侧：库内规则多针对真实工具的固定管道名；本卡管道名可自定义（默认 `cskf-lab-pipe`），不能只按名称匹配。真正稳定的判据是“非常见进程创建/连接非系统管道名 + 命令行/映像路径/同机时间线”，以及远程时“4624 Type 3 登录后紧接 5140 IPC$ 与 445 连接”。Sysmon 17/18 属中高噪声事件（数据库、Exchange、浏览器等大量合法命名管道），应按环境基线排除已知系统管道后再启用。
- ATT&CK 对照：T1021.002（Remote Services: SMB/Windows Admin Shares，`https://attack.mitre.org/techniques/T1021/002/`，2026-12-22 核对；页面以 SMB 与管理共享 `C$`/`ADMIN$`/`IPC$` 为主要描述，未单独点名命名管道，本卡经 SMB 的 IPC$ 传输命名管道，归入该子技术属相邻引用，不作为页面原文表述）与 T1570（Lateral Tool Transfer，`https://attack.mitre.org/techniques/T1570/`，2026-12-22 核对；本卡只回显演示，不传送文件或工具）。库内衔接资料：[Windows 审计与 Sysmon 检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)（4624 Type 3、5140/5145、Sysmon 17/18 管道事件）、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)（T1021.002 与 `smb.named_pipe`）、[横向移动机制检测映射](../../../网络与内网移动/横向移动机制/检测映射.md)（`\svcctl`、`\atsvc`、`\winreg`、`\tsched` 等管道名特征）、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（命名管道异常）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [olafhartong 模块化 Sysmon 检测配置](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md) 中的 `17_18_pipe_event` 规则组（[include_all.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/17_18_pipe_event/include_all.xml)、[include_cobaltstrike.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/17_18_pipe_event/include_cobaltstrike.xml)、[include_Havoc_C2.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/17_18_pipe_event/include_Havoc_C2.xml)）、[SMB观察](../../../协议命令卡/SMB观察.md)（445/139 与签名）、[atomic-red-team T1021.002](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/上游原文/atomic-red-team/atomics/T1021.002/T1021.002.md) 与 [T1570](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/上游原文/atomic-red-team/atomics/T1570/T1570.md)（上游技术用例原文，仅链接）。库内针对本卡的 Sigma/狩猎规则命中条件与精确字段映射：写卡时回填。

## 清理与回滚

- 停止程序：前台运行时按 Ctrl+C/Ctrl+Break（等待分片 ≤100ms 内退出 0 并写 `pipe.stop`），或在隔离靶场用 `taskkill /IM 命名管道P2P.exe /F` 结束自建进程；用 `tasklist | findstr 命名管道P2P` 确认没有残留进程。
- 释放管道对象：正常路径由 `DisconnectNamedPipe` 与 `CloseHandle` 释放，异常终止时进程退出后内核对象自动回收；复验用 PowerShell `Get-ChildItem \\.\pipe\ | Where-Object { $_.PSChildName -eq 'cskf-lab-pipe' }` 应无输出（换成实际使用的 `<PIPE_NAME>`），再启动同名服务端应能成功（若仍报退出 4 说明还有残留进程）。
- 删除编译产物与临时文件：`命名管道P2P.exe`、`命名管道P2P.obj`、日志重定向文件（如 `server.jsonl`、`client.jsonl`、`client1.jsonl`、`client2.jsonl`）、为测试临时创建的 `cskf.json`；确认仓库与工作目录中没有这些文件。
- 清除环境变量：删除当前 shell 会话中的 `CSKF_PIPE_NAME`、`CSKF_MAX_FRAME`、`CSKF_CONFIG`（Bash `unset CSKF_PIPE_NAME CSKF_MAX_FRAME CSKF_CONFIG`，PowerShell `Remove-Item Env:CSKF_PIPE_NAME, Env:CSKF_MAX_FRAME, Env:CSKF_CONFIG -ErrorAction SilentlyContinue`）。
- 远程实验回滚：先停掉带 `--allow-remote` 的服务端（不带该开关重启即恢复仅本机）；如为实验临时加了 445 入站防火墙规则，按规则名删除；在客户端清理到靶机的 SMB 会话（`net use \\<SERVER_NAME>\IPC$ /delete`，或注销使用过的靶场账户）；若用域账户做过网络登录，在目标机确认没有残留会话后恢复靶场快照。程序自身不监听 445，也不改动 SMB 或防火墙配置。
- 复验：`netstat -ano | findstr :445` 只剩系统 SMB 监听（没有本程序创建的监听）；普通新会话中上述 `CSKF_*` 环境变量不存在；工作目录只剩源码；`cl`/`g++` 生成的中间文件已删除；日志文件已按受控方式删除。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、配置注入、日志字段、退出码与短码、脱敏规则。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：第 2 节长度前缀帧与异常处理、第 4.2 节命名管道默认 `length-prefix`、第 8.3 节差异记录。
- [自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：仅作对照，本卡不使用其端点。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-07 的用途、依赖说明。
- [Windows 审计与 Sysmon 检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[横向移动机制检测映射](../../../网络与内网移动/横向移动机制/检测映射.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[SMB观察](../../../协议命令卡/SMB观察.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 及 `17_18_pipe_event` 规则组：检测观测衔接资料（只作相对链接，未复制其内容）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-07 需求行、使用说明与完成标准。

### 官方文档与第三方资料（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：CreateNamedPipeW | <https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-createnamedpipew> | 签名；`lpName` 为 `\\.\pipe\*pipename*`、≤256 字符、不区分大小写；`dwOpenMode`（`PIPE_ACCESS_DUPLEX`、`FILE_FLAG_FIRST_PIPE_INSTANCE`、`FILE_FLAG_OVERLAPPED`）；`dwPipeMode`（`PIPE_TYPE_BYTE`/`PIPE_TYPE_MESSAGE`、`PIPE_READMODE_BYTE`/`MESSAGE`、`PIPE_WAIT`/`PIPE_NOWAIT`、`PIPE_ACCEPT_REMOTE_CLIENTS`/`PIPE_REJECT_REMOTE_CLIENTS` 属此参数）；`nMaxInstances` 取值与超限 `ERROR_INVALID_PARAMETER`；`nDefaultTimeOut=0` 按 50ms；`lpSecurityAttributes=NULL` 的默认 ACL（LocalSystem、Administrators、Creator Owner 完全控制，Everyone 与匿名可读）；各实例参数需一致；客户端初始为字节读模式 |
| Microsoft Learn：ConnectNamedPipe | <https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-connectnamedpipe> | 返回值语义：`ERROR_PIPE_CONNECTED`（调用前已连接，连接仍有效）、`ERROR_NO_DATA`（前一客户端已关闭）、`ERROR_PIPE_LISTENING`（非阻塞模式无客户端）、重叠时 `ERROR_IO_PENDING`；`DisconnectNamedPipe` 后可复用句柄 |
| Microsoft Learn：WaitNamedPipeW | <https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-waitnamedpipew> | `NMPWAIT_USE_DEFAULT_WAIT`（0）、`NMPWAIT_WAIT_FOREVER`（0xFFFFFFFF）；超时失败为 `ERROR_SEM_TIMEOUT`；返回后仍须 `CreateFile` 且可能被其他客户端抢先 |
| Microsoft Learn：CreateFileW | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew> | 命名管道客户端用法（`OPEN_EXISTING`）；管道不存在 `ERROR_FILE_NOT_FOUND`、实例全忙 `ERROR_PIPE_BUSY`；同步/重叠与 `FILE_FLAG_OVERLAPPED` |
| Microsoft Learn：Pipe Names | <https://learn.microsoft.com/en-us/windows/win32/ipc/pipe-names> | `\\ServerName\pipe\PipeName`、`ServerName` 为 `.` 时本机；完整名称 ≤256 字符、不区分大小写；服务端只能用 `\\.\pipe\PipeName`；管道名部分不得含反斜杠 |
| Microsoft Learn：Named Pipe Type, Read, and Wait Modes | <https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-type-read-and-wait-modes> | 字节模式与消息模式差异、`ERROR_MORE_DATA`；`PIPE_WAIT` 为默认阻塞；`PIPE_NOWAIT` 为 LAN Manager 2.0 兼容且不应拿来实现异步 I/O，`ReadFile` 返回 `ERROR_NO_DATA`、`ConnectNamedPipe` 返回 `ERROR_PIPE_LISTENING`；客户端默认字节读模式；`SetNamedPipeHandleState` 可改模式 |
| Microsoft Learn：Named Pipes（概述） | <https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipes> | 任意进程可作服务端或客户端（P2P）；服务端服务运行时远程可访问；本地专用建议拒绝 NETWORK 访问或改用本地 RPC |
| Microsoft Learn：Named Pipe Security and Access Rights | <https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights> | 默认安全描述符、`FILE_CREATE_PIPE_INSTANCE` 与 `FILE_GENERIC_WRITE` 的关系、网络登录与终端服务会话 SID 对远程访问的限制 |
| Microsoft Learn：Named Pipe Instances | <https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-instances> | 多实例策略（每实例一线程、重叠 I/O、完成例程），本卡取单实例顺序服务 |
| Microsoft Learn：ImpersonateNamedPipeClient | <https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-impersonatenamedpipeclient> | 仅服务端可调用、模拟最后一条消息的客户端上下文、`RevertToSelf` 恢复、失败必须检查返回值；本卡不调用 |
| Microsoft Sysinternals：Sysmon 与 Sysmon 事件 | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>、<https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 17/18 记录命名管道创建与连接；日志通道 `Microsoft-Windows-Sysmon/Operational`、时间为 UTC；事件 3 默认禁用 |
| Microsoft Learn：Security 事件 5140 | <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-5140> | `Audit File Share` 子类别；每个登录会话首次访问共享对象时生成一次；字段 `SubjectUserName`、`SubjectDomainName`、`SubjectLogonId`、`ObjectType=File`、`IpAddress`、`IpPort`、`ShareName`（`\\*\SHARE_NAME`）、`ShareLocalPath`、`AccessMask=0x1`、`AccessList`；IPC$ 的本地路径为空 |
| Microsoft Learn：Security 事件 4624 | <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4624> | `LogonType 3` 为 Network（从网络登录本机）；字段 `LogonType`、`IpAddress`、`IpPort`、`AuthenticationPackageName`、`LogonProcessName`、`TargetUserName`；Kerberos 登录通常无工作站名，NTLM 登录通常无 TCP/IP 明细 |
| Microsoft Learn：SMB signing overview | <https://learn.microsoft.com/en-us/windows-server/storage/file-server/smb-signing-overview> | 签名算法（SMB 2.02 HMAC-SHA-256、SMB 3.0 AES-CMAC、Win11/Server 2022 起 AES-128-GMAC）；`RequireSecuritySignature` 注册表位置；域控制器默认要求签名；SMB 3.1.1 预认证完整性；Win11 24H2 起审计不支持签名的客户端（SMBClient/SMBServer Audit 事件） |
| Microsoft Learn：SMB traffic protection | <https://learn.microsoft.com/zh-hk/Windows-server/storage/file-server/smb-secure-traffic> | 命名管道与 RPC 走 IPC；SMB2+ 不使用 NetBIOS 137–139，直连 445；Win11 24H2/Server 2025 默认防火墙规则不再含 137–139 |
| Microsoft Learn：SMB feature descriptions | <https://learn.microsoft.com/zh-tw/windows-server/storage/file-server/smb-feature-descriptions> | SMB 端口 445、Server 2025 默认需要签名等特性说明 |
| Microsoft Learn：Internet firewalls 与文件共享端口 | <https://learn.microsoft.com/zh-hk/troubleshoot/windows-client/networking/internet-firewalls-prevent-browsing-file-sharing> | SMB 使用的 135–139（TCP/UDP）与直接托管 SMB 的 445 |
| Microsoft Learn：Windows 服务端口表 | <https://learn.microsoft.com/zh-hk/previous-versions/tn-archive/cc526460(v=technet.10)> | CIFS/SMB 445、NetBIOS 137/139 等端口归属 |
| MITRE ATT&CK：T1021.002 | <https://attack.mitre.org/techniques/T1021/002/> | Remote Services: SMB/Windows Admin Shares（横向移动战术；以 SMB 与管理共享为主，未单独点名命名管道） |
| MITRE ATT&CK：T1570 | <https://attack.mitre.org/techniques/T1570/> | Lateral Tool Transfer（横向移动战术；本卡不传文件） |
| TrustedSec：Sysmon Community Guide — Named Pipes（第三方） | <https://github.com/trustedsec/SysmonCommunityGuide/blob/HEAD/chapters/named-pipes.md> | 事件 17 在创建命名管道服务端时生成（`EventType=CreatePipe`）、事件 18 在客户端连接时生成（`EventType=ConnectPipe`）；两者的 `RuleName`、`UtcTime`、`ProcessGuid`、`ProcessId`、`PipeName`、`Image` 字段 |

说明：`DisconnectNamedPipe`、`SetNamedPipeHandleState`、`CancelIoEx`、`ConvertStringSecurityDescriptorToSecurityDescriptorW` 四个 API 的 Microsoft Learn 页面在本次联网核对时未取得正文，本卡对它们的行为描述以 SDK 头文件签名、SDDL 语义与本机验证为准，未标注为已在线核对；`PIPE_REJECT_REMOTE_CLIENTS` 所在参数位置以官方参数表与本机 Windows 10 19045 实测为准。

### 许可

本卡源码与文字为项目原创内容，采用 MIT 许可，编写日期 2026-12-22。Windows SDK、命名管道文档、SMB 文档、Sysmon 文档归 Microsoft 所有，ATT&CK 归 The MITRE Corporation 所有，Sysmon Community Guide 归 TrustedSec 及其贡献者所有，仅作出处标注，未复制其代码或正文。示例中的时间戳、可执行文件名、管道名、主机占位名与日志均为虚构测试值；文中不含真实主机名、IP 地址、凭据与密钥。

取得日期：2026-12-22。
