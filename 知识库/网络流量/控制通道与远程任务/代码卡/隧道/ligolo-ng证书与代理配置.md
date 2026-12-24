# ligolo-ng 代理证书与配置（R-C2X-106）
语言/运行时：Bash（证书生成脚本）+ systemd unit（INI 风格）+ Python 3.11+ 标准库离线渲染/自检工具（`ligolo_lab_tool.py`） ｜ 平台与架构：Linux x86_64/aarch64（代理端 root 或 `CAP_NET_ADMIN`；测试 agent 与 OpenSSL 3.x 主机） ｜ 依赖与版本：ligolo-ng 0.9.x（`ligolo-proxy`、`ligolo-agent` 官方发行版，GPL-3.0，按发布页 SHA-256 核对二进制）、OpenSSL 3.x（P-256 自签/测试 CA 证书）、systemd 245+（可选服务封装与 `journalctl`）、Python 3.11+（仅标准库，`ligolo_lab_tool.py`） ｜ 前提与权限：仅已授权隔离靶场与自有测试主机；代理端 `-tun <IFNAME>` 需 root 或 `CAP_NET_ADMIN`；`-api-laddr` 只绑回环；agent 侧校验服务端身份优先使用已导入系统信任库的测试 CA；禁止对未授权主机部署 ｜ 动作：`openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30` 生成带 `subjectAltName` 的测试证书并 `chmod 600 <PROXY_KEY>` → `ligolo-proxy -laddr 0.0.0.0:<PROXY_PORT> -api-laddr 127.0.0.1:<API_PORT> -certfile <PROXY_CERT> -keyfile <PROXY_KEY> -tun <IFNAME> -nobanner` → `ligolo-agent -connect <PROXY_HOST>:<PROXY_PORT> -retry`（自签未入信任库才加 `-ignore-cert`）→ 代理控制台 `session`、`ifcreate`、`route_add`、`tunnel_start` → 观测持久 TLS/重连、TUN 接口与 `Agent joined`/`Starting tunnel` 日志 ｜ 占位符：`<PROXY_HOST>`、`<PROXY_IP>`、`<PROXY_PORT>`、`<API_PORT>`、`<IFNAME>`、`<PROXY_CERT>`、`<PROXY_KEY>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-106，面向防守方与学习者，说明 ligolo-ng 0.9.x「代理端 TLS 证书固定 + 反向 agent 建连 + TUN 接口与路由隧道」的组成、运行条件、配置语义与检测观测面。整卡包含两个可校验单文件模板 `certgen.sh`（离线证书生成）与 `ligolo-proxy.service`（可选 systemd 封装），以及辅助工具 `ligolo_lab_tool.py`（12 段）：该工具只负责 D02 四层配置合并、把非凭据占位符渲染成可复制的命令与配置文本、做回环绑定/证书权限/危险开关/控制台顺序的静态断言并输出 D02 JSON Lines 日志；**不实现 ligolo-ng 协议、不启动代理或 agent、不执行隧道命令**。

数据流向：agent 在靶场内主动向 `<PROXY_HOST>:<PROXY_PORT>` 发起 TLS 长连接；代理端控制台把该会话接入 TUN 设备 `<IFNAME>`，通过 `route_add` 把目标网段路由到 TUN，再由 `tunnel_start` 启动转发。因此代理端看到的是一条来自 agent 的持久入站 TLS 连接，靶场主机不需要对代理端开放入站监听，而代理端的 `<PROXY_PORT>` 则是必须放行的入站面（默认常见 11601）。`-api-laddr` 提供的代理控制台 API 只绑 `127.0.0.1:<API_PORT>`，不与数据面共用端口。

安全边界：所有示例只使用本机回环地址 `127.0.0.1`、保留测试名 `localhost`、`lab.test`、自建测试 CA/自签测试证书与尖括号占位符；不写真实域名、公网 IP、密钥、令牌或外部服务地址。二进制只从官方发行版获取并核对 SHA-256；测试证书与私钥不入库，靶场结束即删除并撤销手工导入的测试 CA。ligolo-ng 的控制帧与隧道数据帧由其自身协议定义，**不套用** D03 信封或 D04 HTTP 接口；D02 只约束本卡辅助工具 `ligolo_lab_tool.py` 的配置注入、JSON Lines 日志与退出码 0–4。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。证书与 TLS 对照见 [自签测试CA与校验](../transport/自签测试CA与校验.md)、[mTLS双向证书通道](../transport/mTLS双向证书通道.md)，同目录隧道卡见 [frp隧道与系统服务封装](frp隧道与系统服务封装.md) 与 [Chisel封装与认证配置](Chisel封装与认证配置.md)；本卡按任务限制只写目标文件，未改目录 `README.md` 与交接清单。

证据状态：**文档核对**。卡内参数、证书命令、控制台步骤与检测面按交接行 R-C2X-106、库内文档与 ligolo-ng 0.9.x 公开命令行约定交叉核对；本次**未下载或运行 `ligolo-proxy`/`ligolo-agent`、未启动 TUN 接口、未采集实机日志或抓包**，证据状态不写成 `靶场实测`。具体 flag 拼写与默认端口以目标 0.9.x 二进制 `-h` 输出复核。

### 调用链关键约定与易错点

1. **证书身份固定靠 SAN，不靠 CN**。`openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 -subj "/CN=<PROXY_HOST>" -addext "subjectAltName=DNS:<PROXY_HOST>,IP:<PROXY_IP>" -keyout <PROXY_KEY> -out <PROXY_CERT>` 中，`-nodes` 在 OpenSSL 3.x 等价于 `-noenc`（生成无口令私钥，仅靠 `chmod 600 <PROXY_KEY>` 保护），`-days 30` 限定测试证书有效期；`-addext` 写入的 SAN 才是现代 Go/浏览器 TLS 校验依据。若 agent 的 `-connect` 使用 IP 字面量，SAN 必须含 `IP:<PROXY_IP>`（写成 `DNS:127.0.0.1` 会主机名不匹配）；若使用主机名，则须含 `DNS:<PROXY_HOST>`。`<PROXY_HOST>` 与 `<PROXY_IP>` 都填靶场值，不写公网域名或真实公网 IP。生成后用 `openssl x509 -in <PROXY_CERT> -noout -subject -issuer -dates -fingerprint -sha256 -ext subjectAltName` 核对，记录 SHA-256 指纹供与流量侧证书比对。
2. **测试 CA / 自签 / 危险开关三条信任路径不可混用**。首选：用自建测试 CA 签发代理证书，把 CA 公钥证书导入 agent 所在靶场的系统信任库后运行 `ligolo-agent -connect <PROXY_HOST>:<PROXY_PORT> -retry`，此时服务端身份由 CA 链与 SAN 双重固定；次选：代理端直接用自签证书，且**仅在隔离靶场、该自签证书未入信任库时**给 agent 加 `-ignore-cert`（跳过校验会失去服务端身份固定，检测侧只看到自签证书指纹）；`-selfcert` 只用于 agent 一次性实验，重启 agent 会重新生成证书、破坏稳定指纹，不能写进需要稳定关联的靶场模板。上述两个危险开关互斥，本卡辅助工具默认拒绝，只有显式 `--allow-unsafe-flag` 且配合 `--one-shot-experiment` 才允许渲染成文本。
3. **API 与数据面端口必须分开，且 API 永远只绑回环**。ligolo-ng 0.9.x 的 `-laddr` 与 `-api-laddr` 默认值常同为 `11601`，若只改 `-laddr 0.0.0.0:<PROXY_PORT>` 而忘记把 `-api-laddr` 设为 `127.0.0.1:<API_PORT>`（如 `<API_PORT>=11602`），代理端会因端口占用启动失败，或更糟地把控制台 API 暴露到非回环地址。本卡固定 `-api-laddr 127.0.0.1:<API_PORT>`，辅助工具断言其地址前缀为 `127.0.0.1`、且 `<API_PORT> != <PROXY_PORT>`；不得改为 `0.0.0.0` 或靶场网卡地址。
4. **TUN 接口是权限与检测的交汇点**。`-tun <IFNAME>` 创建 Linux TUN 字符设备与网络接口需要 root 或 `CAP_NET_ADMIN`；systemd 封装可用 `AmbientCapabilities=CAP_NET_ADMIN` 与 `CapabilityBoundingSet=CAP_NET_ADMIN` 避免完整 root，但该能力仍能改动本机网络配置，只在隔离靶机使用。创建后用 `ip link show <IFNAME>` 与 `ip -d link show dev <IFNAME>` 核对 `tun` 类型，内核日志（`dmesg`/`journalctl -k`）可见 `tun` 设备创建记录；清理时先停止 agent 与代理，再确认接口随进程退出消失，必要时由 root 执行 `ip link delete <IFNAME>`。
5. **控制台顺序 `session` → `ifcreate` → `route_add` → `tunnel_start` 有先后依赖**。`session` 列出并选中已加入的 agent 会话；`ifcreate` 在代理端创建/绑定 TUN 接口；`route_add <CIDR>` 把靶场内网网段写入路由表指向 TUN；`tunnel_start` 才真正启用隧道转发。先 `route_add` 再 `ifcreate` 或跳过 `session` 都会失败。`<CIDR>` 只写靶场隔离网段（如 `127.0.0.0/8` 或自有私网子网），禁止在本卡模板里写 `0.0.0.0/0` 全量路由。
6. **`-retry` 与 `-nobanner` 的可观测性差异**。`-retry` 让 agent 在断线或服务端暂不可达时按内部退避反复重连，产生周期性 TLS ClientHello 与连接脉冲，是「持久 TLS + 重连」检测规则的核心来源；`-nobanner` 只关闭代理端启动横幅，不改变 TLS 握手、证书或重连行为。代理端日志中的 `Agent joined` 对应会话建立、`Starting tunnel` 对应 `tunnel_start`，二者配合可区分「仅连上但未开隧道」与「已转发流量」两个阶段。
7. **校验分层**：`python3 -m py_compile ligolo_lab_tool.py` 只查语法；`python3 ligolo_lab_tool.py --selftest` 做纯离线内存断言（无网络、无落盘）；`--verify-cert` 核对已有 `<PROXY_CERT>`/`<PROXY_KEY>` 的 PEM 格式、权限 0600 与 SAN（可选调用 `openssl x509`）；`--render` 把渲染文本写入指定暂存目录。三者都不证明 `ligolo-proxy`/`ligolo-agent` 已连通，端到端须以进程、监听、TUN 与原生日志交叉确认。

下表为清单行调用链的单行命令对照（均在隔离靶场执行，`<...>` 由辅助工具或操作者按占位符表替换）：

| 步骤 | 单行命令 | 预期与边界 |
| --- | --- | --- |
| 自签代理证书 | `openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 -subj "/CN=<PROXY_HOST>" -addext "subjectAltName=DNS:<PROXY_HOST>,IP:<PROXY_IP>" -keyout <PROXY_KEY> -out <PROXY_CERT>` | 生成 P-256 自签证书与无口令私钥；SAN 含主机与 IP；测试有效期 30 天 |
| 收紧私钥权限 | `chmod 600 <PROXY_KEY>` | 仅当前用户可读写；`stat -c '%a %n' <PROXY_KEY>` 预期 `600`；私钥不入库、不进日志 |
| 离线核对证书 | `openssl x509 -in <PROXY_CERT> -noout -subject -issuer -dates -fingerprint -sha256 -ext subjectAltName` | 核对 CN、签发者、有效期、SAN 与 SHA-256 指纹；配合 `openssl verify -CAfile <测试CA>` 验链 |
| 启动代理端 | `ligolo-proxy -laddr 0.0.0.0:<PROXY_PORT> -api-laddr 127.0.0.1:<API_PORT> -certfile <PROXY_CERT> -keyfile <PROXY_KEY> -tun <IFNAME> -nobanner` | 需 root 或 `CAP_NET_ADMIN`；`<API_PORT>` 与 `<PROXY_PORT>` 不同且 API 只绑回环 |
| agent 建连（已装测试 CA） | `ligolo-agent -connect <PROXY_HOST>:<PROXY_PORT> -retry` | 由系统信任库中的测试 CA 与 SAN 固定服务端身份；断线自动重连 |
| agent 建连（自签未入信任库） | `ligolo-agent -connect <PROXY_HOST>:<PROXY_PORT> -retry -ignore-cert` | **仅隔离靶场**；跳过服务端证书校验，须用证书指纹另外核对；不写入生产模板 |
| 代理控制台 | `session` → `ifcreate` → `route_add <CIDR>` → `tunnel_start` | 在 `127.0.0.1:<API_PORT>` 的代理控制台依次执行；`<CIDR>` 限靶场网段 |
| 观测与回滚 | `ip link show <IFNAME>`；`ss -lntp`；`journalctl -u ligolo-proxy.service`；`ps -eo user,pid,comm,args` | 观察 TUN、端口、进程与 `Agent joined`/`Starting tunnel`；结束按「清理与回滚」逐项撤销 |

## 配置、占位符与日志

占位符按 D02 第 2 节与 R-C2X-106 清单行，只列本卡用到的项：D02 固定表内为 `<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>`；`<PROXY_CERT>`/`<PROXY_KEY>` 对应 D02 2.3 的 `<TLS_CERT>`/`<TLS_KEY>` 角色并使用清单行命名；其余 5 个为清单行卡内声明（跨卡复用前由维护者登记 D02/D18，本卡按约定不改公共表）。Python 工具无编译期宏，四层优先级为「命令行 > `CSKF_*` 环境变量 > JSON 字段（`--config` > `CSKF_CONFIG` > `./cskf.json`）> 模块常量 `DEFAULTS`（相当于编译期宏层）」；空字符串 `CSKF_*` 视为未设置。

| 占位符 | 来源、类型与默认值 | JSON 字段 | 外层环境变量（D02 注入） | 命令行 / Python 常量层 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<PROXY_HOST>` | 清单行，host，默认 `localhost` | `proxy_host` | `CSKF_PROXY_HOST` | `--proxy-host` / `DEFAULTS["proxy_host"]` | 代理证书 CN 与 `DNS:` SAN 以及 agent `-connect` 的主机部分；仅 `localhost`/`lab.test`/回环或 RFC1918 私网对应名，不写真实公网域名 |
| `<PROXY_IP>` | 清单行，ip，默认 `127.0.0.1` | `proxy_ip` | `CSKF_PROXY_IP` | `--proxy-ip` / `DEFAULTS["proxy_ip"]` | 代理证书 `IP:` SAN；仅 IPv4 字面量，示例用 `127.0.0.1`，拒绝 `0.0.0.0` 与公网地址 |
| `<PROXY_PORT>` | 清单行，uint16，默认 `11601` | `proxy_port` | `CSKF_PROXY_PORT` | `--proxy-port` / `DEFAULTS["proxy_port"]` | `ligolo-proxy -laddr 0.0.0.0:<PROXY_PORT>` 与 agent `-connect` 的端口；1024–65535，不得与 `<API_PORT>` 相同 |
| `<API_PORT>` | 清单行，uint16，默认 `11602` | `api_port` | `CSKF_API_PORT` | `--api-port` / `DEFAULTS["api_port"]` | 代理控制台 `-api-laddr 127.0.0.1:<API_PORT>`；1024–65535，固定只绑回环，不得与 `<PROXY_PORT>` 相同 |
| `<IFNAME>` | 清单行，string，默认 `ligolo0` | `ifname` | `CSKF_IFNAME` | `--ifname` / `DEFAULTS["ifname"]` | `-tun <IFNAME>` 的 TUN 接口名；`^[A-Za-z0-9_-]{1,15}$`（Linux `IFNAMSIZ`），创建需 root 或 `CAP_NET_ADMIN` |
| `<PROXY_CERT>` | 清单行，path，默认 `./certs/proxy.crt`；对应 D02 `<TLS_CERT>` | `proxy_cert` | `CSKF_PROXY_CERT` | `--proxy-cert` / `DEFAULTS["proxy_cert"]` | 代理端 PEM 证书路径（自签或测试 CA 签发，SAN 含 `<PROXY_HOST>` 与 `<PROXY_IP>`）；长度 ≤260，不入库 |
| `<PROXY_KEY>` | 清单行，path，默认 `./certs/proxy.key`；对应 D02 `<TLS_KEY>` | `proxy_key` | `CSKF_PROXY_KEY` | `--proxy-key` / `DEFAULTS["proxy_key"]` | 代理端 P-256 私钥 PEM；`chmod 600`，仅当前用户可读；工具只查权限与 PEM 头，不读取或输出私钥内容 |
| `<CONFIG_FILE>` | D02 2.4，path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` / `DEFAULTS` 外层入口常量 | 可选 JSON 覆盖文件；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键；显式指定但不存在退出 1（`E_ARG`） |
| `<LOG_FILE>` | D02 2.4，path，默认 `./cskf.jsonl` | `log_file` | `CSKF_LOG_FILE` | `--log-file` / `./cskf.jsonl` | 仅辅助工具写 D02 JSONL 日志（`0600` 追加）；`--selftest` 强制写 `stderr` 不落盘；`-` 表示 `stderr`；不是 ligolo-ng 原生日志 |
| `<LOG_LEVEL>` | D02 2.4，enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` / `INFO` | 辅助工具日志过滤级别 `DEBUG`/`INFO`/`WARN`/`ERROR`；与代理端 stdout/journald 文本日志相互独立 |

辅助工具的其余固定值（不另设 `<...>` 占位符）：`ca_mode` 取 `selfsigned` 或 `testca`（默认 `selfsigned`），`route_cidr` 默认 `127.0.0.0/8`（仅靶场网段）；`ignore_cert`、`selfcert` 默认 `False`，渲染含危险开关的文本时必须显式传 `--allow-unsafe-flag`，其中 `selfcert` 还须 `--one-shot-experiment`。CA 信任导入（如把测试 CA 复制到 `/usr/local/share/ca-certificates/` 并执行 `update-ca-certificates`）只在 agent 靶场手工进行，本卡工具不修改系统信任库。

隔离靶场 `cskf.json` 示例（合法 JSON，无注释与尾随逗号；只含本卡字段，默认全部回环地址）：

```json
{
  "proxy_host": "localhost",
  "proxy_ip": "127.0.0.1",
  "proxy_port": 11601,
  "api_port": 11602,
  "ifname": "ligolo0",
  "proxy_cert": "./certs/proxy.crt",
  "proxy_key": "./certs/proxy.key",
  "ca_mode": "selfsigned",
  "ignore_cert": false,
  "selfcert": false,
  "route_cidr": "127.0.0.0/8",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取 JSON 只产生本机文件读访问；`config.loaded` 只记合并后的非敏感地址与端口摘要，不打印 JSON 原文、私钥内容或证书主体。

辅助工具按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM、每行一个对象 ≤4 KiB、不美化）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `ligoloconf`）、`event`、`session_id`（本卡无会话标识恒为 `""`）、`task_id`（恒为 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符，去换行并脱敏），可选 `err`、`remote_addr`、`bytes`、`duration_ms`，不新增扩展字段。事件名：`config.loaded`、`config.unknown_fields`、`cert.checked`、`render.done`、`selftest.ok`、`verify.ok`、`fatal`。下列为**虚构示意输出**（时间戳非实测），ligolo-ng 原生日志则是终端/journald 文本行而非该 JSONL：

```jsonl
{"ts":"2026-12-23T08:00:00.101Z","level":"INFO","component":"ligoloconf","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"lab configuration validated","remote_addr":"127.0.0.1:11601"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"ligoloconf","event":"cert.checked","session_id":"","task_id":"","rc":0,"msg":"P-256 PEM cert and 0600 key verified; SAN includes localhost and 127.0.0.1","bytes":512}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"ligoloconf","event":"render.done","session_id":"","task_id":"","rc":0,"msg":"staging files rendered; no unsafe flags","bytes":3840}
{"ts":"2026-12-23T08:00:01.050Z","level":"INFO","component":"ligoloconf","event":"selftest.ok","session_id":"","task_id":"","rc":0,"msg":"offline command and policy checks passed","bytes":5}
{"ts":"2026-12-23T08:00:02.210Z","level":"ERROR","component":"ligoloconf","event":"fatal","session_id":"","task_id":"","rc":3,"msg":"lab tool aborted","err":"E_VERIFY: API must bind loopback only (-api-laddr 127.0.0.1:<API_PORT>)"}
```
条件：仅在隔离靶场运行辅助工具时查看；日志文件权限收紧为 0600，用完删除且不提交；每行可用 `jq -c .` 校验，`rc` 只取 0–4，`bytes` 在 `selftest.ok` 中表示通过的自检组数而非网络流量字节数。
检测/噪声：这是辅助工具的自有记录，不是内核、systemd 或 ligolo-ng 原生遥测，不能单独作为「隧道已建立」的证据；`Agent joined`/`Starting tunnel`、`ip link` 与 TLS 连接需另行核对（见收尾「对应检测观测」），日志中绝不出现私钥内容或真实主机地址。

| 退出码 | 短码 | 触发场景（`ligolo_lab_tool.py` 返回值） | 与第三方命令/运行态的区别 |
| --- | --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 离线断言全部通过；`--render` 成功写出暂存文件；`--verify-cert` 证书与私钥权限/SAN 核对通过 | `openssl req`/`openssl verify` 自身成功也返回 0；`ligolo-proxy`/`ligolo-agent` 是否连通不由辅助工具退出码表示 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值（自定义解析器错误固定归 1，不用 argparse 默认 2）；模式非零选一；`<PROXY_PORT>`/`<API_PORT>` 越界或相同；`<PROXY_HOST>`/`<PROXY_IP>` 非回环/私网；`<IFNAME>` 非法或超 15 字符；`<CIDR>` 非回环/私网；危险开关未授权；显式 `--config` 不存在；`--render` 缺 `--out-dir` 或指向系统根目录 | `ligolo-proxy` 命令行参数错误通常返回非 0（原生退出码不按 D02 分类），须查其 stderr 与 journald |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 子进程 `openssl` 调用超过 20 秒护栏（`E_TIMEOUT`）；非权限类文件 I/O 或未预期异常（`E_INTERNAL`） | agent `-retry` 运行期连接超时**不退出进程**，应看 connection 重试脉冲与代理端日志 |
| 3 | `E_JSON` / `E_VERIFY` | JSON BOM、非 UTF-8、语法错、重复键、顶层非对象、超 1 MiB（`E_JSON`）；字段类型不符、整数解析失败、PEM 头缺失、私钥权限非 0600、SAN 缺 `<PROXY_HOST>` 或 `<PROXY_IP>`、API 未绑回环、unit 缺 `CAP_NET_ADMIN`、控制台顺序错、渲染文本残留 `<...>`（`E_VERIFY`）；`openssl verify` 非零退出 | 权限拒绝读文件优先归 4；`E_VERIFY` 表示离线静态核验失败，不等同于运行时 TLS 握手失败 |
| 4 | `E_PERM` | JSON、证书或私钥文件读取被拒（`PermissionError`）；`openssl` 子进程报 `permission denied`；写暂存目录权限不足；`ip link`/`CAP_NET_ADMIN` 缺失（运行态语义） | 运行态 TUN 创建失败由代理端 stderr 与 `journalctl -k` 观测；辅助工具本身不创建 TUN |

构建：`python3 -m py_compile ligolo_lab_tool.py`（Python 3.11+ 标准库，仅做语法编译检查，产生的 `__pycache__` 不提交；`certgen.sh` 用 `bash -n certgen.sh` 校验语法；`ligolo-proxy.service` 用 `systemd-analyze verify ligolo-proxy.service` 校验单元；ligolo-ng 0.9.x 官方二进制按发布页 SHA-256 核对后放入 `/usr/local/bin/ligolo-proxy` 与 `/usr/local/bin/ligolo-agent`，二进制不入库）。

校验：`python3 ligolo_lab_tool.py --selftest`（离线内存断言，无网络无落盘，期望 stdout 出现 `selftest ok:` 且退出码 0）；`python3 ligolo_lab_tool.py --verify-cert`（核对已有 `<PROXY_CERT>`/`<PROXY_KEY>` 的 PEM 头、0600 权限与 SAN，可加 `--openssl-check` 调用 OpenSSL 3.x 解析 SAN）；随后用 `python3 ligolo_lab_tool.py --render --out-dir <本地暂存目录>` 渲染命令与配置文本，在隔离靶机按渲染结果执行并以 `openssl verify`、`ip link show <IFNAME>` 与 `Agent joined`/`Starting tunnel` 做端到端确认。

## 代码单元

`certgen.sh` 与 `ligolo-proxy.service` 各自为完整单文件；`ligolo_lab_tool.py` 按职责分为 12 段（下方小节 3–14），按段序拼合（去掉各块首行段标注注释）即得完整的 `ligolo_lab_tool.py`。各段中的尖括号占位符只在模板渲染文本中出现，不写进提交的源码常量；`certgen.sh` 的默认值均为隔离靶场回环值。

### 1. `certgen.sh`：离线生成 P-256 代理证书与私钥

本段是完整可执行的证书生成脚本：默认用清单行的 `openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30` 生成带 `subjectAltName` 的自签证书，并 `chmod 600 <PROXY_KEY>`；可选 `testca` 模式先建测试根 CA 再签发代理证书。脚本不联网、不写系统信任库、不打印私钥内容；失败分支在写文件前由 `set -Eeuo pipefail` 与 `umask 077` 收敛。

```bash
#!/usr/bin/env bash
# certgen.sh 第 1/1 段：离线生成 ligolo-ng 代理端 EC P-256 测试证书与私钥
# 用途：为 R-C2X-106 隔离靶场生成自签或测试 CA 签发的代理端证书，并收紧私钥权限。
# 输入：CSKF_PROXY_HOST / CSKF_PROXY_IP / CSKF_PROXY_CERT / CSKF_PROXY_KEY / CSKF_CA_MODE。
# 输出：PEM 证书与 0600 私钥；在 stdout 打印证书指纹（不打印私钥内容）。
# 失败：OpenSSL 报错、SAN 缺失或私钥权限异常时由 set -Eeuo pipefail 非零退出。
set -Eeuo pipefail
# umask 077 保证新建私钥默认仅当前用户可读写，避免短暂暴露为 0644。
umask 077
# 四类配置均由 CSKF_* 环境变量覆盖；默认只指向回环与本地相对路径。
PROXY_HOST="${CSKF_PROXY_HOST:-localhost}"
PROXY_IP="${CSKF_PROXY_IP:-127.0.0.1}"
PROXY_CERT="${CSKF_PROXY_CERT:-./certs/proxy.crt}"
PROXY_KEY="${CSKF_PROXY_KEY:-./certs/proxy.key}"
CA_MODE="${CSKF_CA_MODE:-selfsigned}"
# 仅为输出目录创建 0700 目录；不触碰 /etc/ssl 或任何系统信任锚。
mkdir -p -m 0700 "$(dirname -- "${PROXY_CERT}")" "$(dirname -- "${PROXY_KEY}")"
# 只有 selfsigned 与 testca 两种模式；其他值立即拒绝，避免误生成不可信证书。
if [[ "${CA_MODE}" != "selfsigned" && "${CA_MODE}" != "testca" ]]; then
  echo "E_ARG: CA_MODE must be selfsigned or testca" >&2
  exit 1
fi
# SAN 同时写入 DNS 与 IP 两类条目：IP 字面量连接靠 IP: 项，主机名连接靠 DNS: 项。
SAN="DNS:${PROXY_HOST},IP:${PROXY_IP}"
# 自签模式：单条 openssl req 直接产出证书与无口令私钥，-nodes 等价于 OpenSSL 3.x 的 -noenc。
if [[ "${CA_MODE}" == "selfsigned" ]]; then
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 \
    -subj "/CN=${PROXY_HOST}" -addext "subjectAltName=${SAN}" \
    -keyout "${PROXY_KEY}" -out "${PROXY_CERT}"
# 测试 CA 模式：CA 私钥只保留在离线签发目录，不复制到代理端运行目录。
else
  CA_CERT="$(dirname -- "${PROXY_CERT}")/test-ca.crt"
  CA_KEY="$(dirname -- "${PROXY_KEY}")/test-ca.key"
  CSR="$(dirname -- "${PROXY_CERT}")/proxy.csr"
  # 测试根 CA 带 basicConstraints=CA:TRUE 与 keyCertSign，仅用于 30 天靶场实验。
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 \
    -subj "/CN=cskf-ligolo-lab-ca" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -keyout "${CA_KEY}" -out "${CA_CERT}"
  chmod 600 "${CA_KEY}"
  # CSR 携带 SAN 与 serverAuth 扩展用途，后续由 -copy_extensions copy 带入叶证书。
  openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
    -subj "/CN=${PROXY_HOST}" -addext "subjectAltName=${SAN}" \
    -addext "extendedKeyUsage=serverAuth" \
    -keyout "${PROXY_KEY}" -out "${CSR}"
  # 签发叶证书；ca.srl 为临时序列号文件，靶场结束随签发目录一并删除。
  openssl x509 -req -in "${CSR}" -CA "${CA_CERT}" -CAkey "${CA_KEY}" \
    -CAcreateserial -days 30 -copy_extensions copy -out "${PROXY_CERT}"
  # 离线验链：确保叶证书确由本测试 CA 签发且用途符合 TLS 服务端。
  openssl verify -CAfile "${CA_CERT}" -purpose sslserver "${PROXY_CERT}"
  rm -f -- "${CSR}"
fi
# 清单行要求：私钥权限强制 0600；随后用 stat 断言，防止 umask 之外的放宽。
chmod 600 -- "${PROXY_KEY}"
KEY_MODE="$(stat -c '%a' -- "${PROXY_KEY}")"
if [[ "${KEY_MODE}" != "600" ]]; then
  echo "E_VERIFY: proxy key mode is ${KEY_MODE}, expected 600" >&2
  exit 3
fi
# 只打印证书主体、签发者、有效期、SAN 与 SHA-256 指纹，供检测侧证书比对。
openssl x509 -in "${PROXY_CERT}" -noout -subject -issuer -dates \
  -fingerprint -sha256 -ext subjectAltName
```
条件：见卡头前提；本段另需 OpenSSL 3.x 与可写的本地输出目录；`<PROXY_HOST>`/`<PROXY_IP>` 仅填回环或靶场私网值，`testca` 模式的 CA 私钥只留在离线签发目录。
检测/噪声：生成阶段无网络连接与 TUN 改动；可观测行为仅为 OpenSSL 读取/写入证书文件与 `chmod 600 <PROXY_KEY>`，auditd 监控证书目录时可看到文件创建与权限变更。

### 2. `ligolo-proxy.service`：代理端 systemd 封装与能力边界

本段是可选的完整 systemd 单元：以 `AmbientCapabilities=CAP_NET_ADMIN` 满足 `-tun <IFNAME>` 的创建条件，避免完整 root；`ExecStart` 只使用清单行参数并把管理 API 固定在 `127.0.0.1:<API_PORT>`，日志交 journald 便于检索 `Agent joined` 与 `Starting tunnel`。单元不含任何证书私钥内容，密钥路径由 `-keyfile <PROXY_KEY>` 指向 0600 文件。

```ini
# ligolo-proxy.service 第 1/1 段：ligolo-ng 代理端服务封装（仅隔离靶场）
# 安装位置：/etc/systemd/system/ligolo-proxy.service，由 root 部署与 enable。
# 输入占位符在部署前由 ligolo_lab_tool.py --render 或人工按占位符表替换。
# 依赖：ligolo-ng 0.9.x /usr/local/bin/ligolo-proxy，systemd 245+，0600 私钥。
[Unit]
Description=CSKF Lab ligolo-ng Proxy (isolated lab only)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
# 数据面 0.0.0.0:<PROXY_PORT> 与回环管理面 127.0.0.1:<API_PORT> 必须分开；
# -nobanner 只关闭启动横幅，不影响 TLS 与日志中的 Agent joined / Starting tunnel。
ExecStart=/usr/local/bin/ligolo-proxy -laddr 0.0.0.0:<PROXY_PORT> -api-laddr 127.0.0.1:<API_PORT> -certfile <PROXY_CERT> -keyfile <PROXY_KEY> -tun <IFNAME> -nobanner
# TUN 创建需要 CAP_NET_ADMIN；只授予该能力而非完整 root，并限定能力边界。
CapabilityBoundingSet=CAP_NET_ADMIN
AmbientCapabilities=CAP_NET_ADMIN
# 禁止提权与访问家目录/临时目录，证书与私钥固定放在 /etc/ligolo/certs 等可读路径。
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
# 不设 PrivateNetwork：否则 agent 无法从靶场网段连入 <PROXY_PORT>。
Restart=on-failure
RestartSec=5
StandardOutput=journal
StandardError=journal
SyslogIdentifier=ligolo-proxy

[Install]
WantedBy=multi-user.target
```
条件：见卡头前提；本段另需 systemd 245+ 且 `/usr/local/bin/ligolo-proxy` 已按 SHA-256 核对；部署前用 `systemd-analyze verify` 检查单元，并确认 `<PROXY_CERT>`/`<PROXY_KEY>` 位于 `ProtectSystem=strict` 下可读的位置。
检测/噪声：`systemctl start ligolo-proxy.service` 产生 systemd 启停记录、journald 中 `ligolo-proxy` 的 `Agent joined`/`Starting tunnel` 文本行，以及 `ip link` 新增 `<IFNAME>` 与内核 `tun` 创建日志；`Restart=on-failure` 会在私钥不可读或端口冲突时产生 5 秒周期重启。

### 3. `ligolo_lab_tool.py` 文件头、默认值与受控错误类型

本段定义辅助工具的模块常量与 D02 退出码载体：`DEFAULTS` 相当于编译期宏层（全部为隔离靶场回环默认值），`CONSOLE_STEPS` 固定清单行的控制台顺序，`CardError` 把受控失败统一带到 `main` 写 JSONL。`--selftest`、`--render`、`--verify-cert` 三种模式互斥，避免默认动作误写文件。

```python
# ligolo_lab_tool.py 第 1/12 段：文件头、常量、默认值与受控错误类型
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ligolo-ng 代理证书与配置离线核验工具（R-C2X-106；仅隔离靶场）。

用途：合并 D02 四层配置，渲染 certgen/proxy/agent/console 文本，做回环绑定、
证书权限、危险开关与控制台顺序的静态断言，输出 D02 JSON Lines 日志。
输入：命令行参数、CSKF_* 环境变量、可选 cskf.json（--config > CSKF_CONFIG > ./cskf.json）。
输出：stdout 摘要，--render 暂存目录文本文件，日志按 D02 第 4 节写 <LOG_FILE> 或 stderr。
失败：CardError 携带 0-4 退出码与 E_* 短码；未预期异常归 E_INTERNAL（2）。
"""
import argparse
import ipaddress
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# D02 第 4 节要求同一张卡内 component 短名保持一致。
COMPONENT = "ligoloconf"
# 下列上限分别来自 D02 2.4（配置文件）、2.1（路径长度）与 4.1（单条日志）。
MAX_CFG_BYTES = 1048576
MAX_PATH_LEN = 260
MAX_LOG_BYTES = 4096
# 调用 openssl 的护栏；超时按 D02 归 E_TIMEOUT（退出码 2）。
SUBPROCESS_TIMEOUT = 20
# 模块常量层（相当于 D02 编译期宏）；值全部为回环/本地靶场默认，不含真实地址。
DEFAULTS = {
    "proxy_host": "localhost",
    "proxy_ip": "127.0.0.1",
    "proxy_port": 11601,
    "api_port": 11602,
    "ifname": "ligolo0",
    "proxy_cert": "./certs/proxy.crt",
    "proxy_key": "./certs/proxy.key",
    "ca_mode": "selfsigned",
    "ignore_cert": False,
    "selfcert": False,
    "route_cidr": "127.0.0.0/8",
    "log_file": "./cskf.jsonl",
    "log_level": "INFO",
}
# D02 2.4 枚举与本卡证书模式枚举；非法值退出 1（E_ARG）。
LOG_LEVELS = ("DEBUG", "INFO", "WARN", "ERROR")
CA_MODES = ("selfsigned", "testca")
# 清单行规定的控制台顺序；顺序断言在 render_console_sequence 中执行。
CONSOLE_STEPS = ("session", "ifcreate", "route_add", "tunnel_start")


class CardError(Exception):
    """受控错误：携带 D02 退出码（0-4）与 E_* 短码，由 main 统一写日志并返回。

    输入 code 为 0-4 分类值，short 为 D02 短码，detail 为单行说明（已脱敏）。
    输出实例供 except 分支读取 code/short/detail；不直接打印到 stdout。
    """
    def __init__(self, code, short, detail):
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail
```
条件：见卡头前提；Python 3.11+ 标准库即可导入，无网络、无 root 要求。
检测/噪声：模块导入不产生任何文件写入或进程外联；`CardError` 只是内部异常类型，无独立可观测行为，随主流程（校验与退出处理）触发。

### 4. `ligolo_lab_tool.py` 命令行解析与四层配置合并

本段实现 D02 第 3 节优先级：命令行 > `CSKF_*` 环境变量 > JSON 字段 > `DEFAULTS`。自定义 `ArgumentParser.error` 把 argparse 默认退出码 2 改为 D02 的 `E_ARG`（1）；`load_json_config` 检查 1 MiB、UTF-8 无 BOM、无重复键与顶层对象，返回合并值及未知字段计数供 `WARN` 记录。

```python
# ligolo_lab_tool.py 第 2/12 段：命令行解析与四层配置合并
class LabParser(argparse.ArgumentParser):
    """把 argparse 的用法错误统一转成 D02 的 E_ARG（退出码 1）。"""
    def error(self, message):
        # argparse 默认以退出码 2 结束；D02 要求参数错误归 1（E_ARG）。
        raise CardError(1, "E_ARG", message)


def build_parser():
    """构造命令行解析器；返回 LabParser 实例，不执行解析。

    输入无；输出含配置入口、占位符选项、危险开关与三种互斥模式的解析器。
    失败分支仅由后续 parse_args 触发 LabParser.error。
    """
    parser = LabParser(prog="ligolo_lab_tool.py", description="ligolo-ng 0.9.x lab config checker")
    # 配置入口：--config > CSKF_CONFIG > ./cskf.json（不在 JSON 内出现）。
    parser.add_argument("--config", default=None, help="optional JSON config path")
    # 七个清单行占位符与各辅助选项；default=None 表示命令行层未提供。
    parser.add_argument("--proxy-host", default=None)
    parser.add_argument("--proxy-ip", default=None)
    parser.add_argument("--proxy-port", type=int, default=None)
    parser.add_argument("--api-port", type=int, default=None)
    parser.add_argument("--ifname", default=None)
    parser.add_argument("--proxy-cert", default=None)
    parser.add_argument("--proxy-key", default=None)
    parser.add_argument("--ca-mode", default=None)
    parser.add_argument("--route-cidr", default=None)
    parser.add_argument("--log-file", default=None)
    parser.add_argument("--log-level", default=None)
    # 危险开关：store_true + default=None 使命令行只在显式给出时覆盖低层。
    parser.add_argument("--ignore-cert", action="store_true", default=None)
    parser.add_argument("--selfcert", action="store_true", default=None)
    # 授权闸门：未传 --allow-unsafe-flag 时渲染危险开关直接退出 1。
    parser.add_argument("--allow-unsafe-flag", action="store_true")
    parser.add_argument("--one-shot-experiment", action="store_true")
    parser.add_argument("--openssl-check", action="store_true")
    parser.add_argument("--out-dir", default=None)
    # 三种模式必须恰好选一个，防止默认动作误落盘或误调用外部工具。
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--selftest", action="store_true")
    group.add_argument("--render", action="store_true")
    group.add_argument("--verify-cert", action="store_true")
    return parser


def load_json_config(path, explicit):
    """读取并校验 JSON 配置层；返回 (dict, 未知键集合)。

    输入 path 为配置路径，explicit 表示是否由 --config/CSKF_CONFIG 显式指定。
    显式指定但不存在归 E_ARG（1）；语法/BOM/非 UTF-8/重复键归 E_JSON（3）；
    读取权限被拒归 E_PERM（4）。
    """
    cfg_path = Path(path)
    if not cfg_path.exists():
        # 默认路径不存在时跳过文件层；显式指定必须存在（D02 第 3.2 节）。
        if explicit:
            raise CardError(1, "E_ARG", "explicit config file not found")
        return {}, set()
    try:
        raw = cfg_path.read_bytes()
    except PermissionError as exc:
        raise CardError(4, "E_PERM", "config read denied") from exc
    except OSError as exc:
        raise CardError(2, "E_INTERNAL", "config read failed: %s" % type(exc).__name__) from exc
    if len(raw) > MAX_CFG_BYTES:
        raise CardError(3, "E_JSON", "config exceeds 1 MiB")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(3, "E_JSON", "UTF-8 BOM is not allowed")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(3, "E_JSON", "config is not valid UTF-8") from exc

    def no_duplicate_keys(pairs):
        # object_pairs_hook 检出重复键；JSON 解析阶段统一归 E_JSON。
        result = {}
        for key, value in pairs:
            if key in result:
                raise CardError(3, "E_JSON", "duplicate JSON key")
            result[key] = value
        return result

    try:
        data = json.loads(text, object_pairs_hook=no_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise CardError(3, "E_JSON", "invalid JSON syntax") from exc
    if not isinstance(data, dict):
        raise CardError(3, "E_JSON", "top-level JSON must be an object")
    return data, set(data.keys()) - set(DEFAULTS.keys())


def coerce_env_value(key, text):
    """按 DEFAULTS 中同名键的类型转换环境变量字符串；失败归 E_VERIFY（3）。"""
    expected = DEFAULTS[key]
    if isinstance(expected, bool):
        if text.lower() not in ("true", "false"):
            raise CardError(3, "E_VERIFY", "boolean env value invalid")
        return text.lower() == "true"
    if isinstance(expected, int):
        try:
            return int(text, 10)
        except ValueError as exc:
            raise CardError(3, "E_VERIFY", "integer env value invalid") from exc
    return text


def merge_config(argv):
    """按 D02 四层优先级合并配置；返回 (merged, unknown_keys, args)。

    输入 argv 为不含脚本名的参数列表；输出合并字典与未知键集合。
    失败：命令行错 E_ARG（1）、JSON 错 E_JSON（3）、env 类型错 E_VERIFY（3）。
    """
    args = build_parser().parse_args(argv)
    explicit = bool(args.config or os.environ.get("CSKF_CONFIG"))
    config_path = args.config or os.environ.get("CSKF_CONFIG") or "./cskf.json"
    json_data, unknown = load_json_config(config_path, explicit)
    merged = dict(DEFAULTS)
    # 第三层：JSON 字段；只接受 DEFAULTS 中声明的键，其余留给 WARN。
    for key in DEFAULTS:
        if key in json_data:
            merged[key] = json_data[key]
    # 第二层：CSKF_<NAME> 环境变量；空串按未设置处理。
    for key in DEFAULTS:
        value = os.environ.get("CSKF_" + key.upper())
        if value is not None and value != "":
            merged[key] = coerce_env_value(key, value)
    # 第一层：命令行参数；仅覆盖显式提供的选项。
    for key in DEFAULTS:
        cli_value = getattr(args, key, None)
        if cli_value is not None:
            merged[key] = cli_value
    return merged, unknown, args
```
条件：见卡头前提；本段另需 JSON 文件为 UTF-8 无 BOM 且 ≤1 MiB；`CSKF_*` 环境变量只在当前靶场 shell 临时设置。
检测/噪声：读取配置不产生目标侧改动；解析失败只输出 `fatal` JSONL，不打印 JSON 原文或环境变量值。

### 5. `ligolo_lab_tool.py` 配置校验与安全闸门

本段把合并后的值按 D02 类型与靶场边界逐项校验：地址限回环/RFC1918、端口限 1024–65535 且数据面与 API 不冲突、接口名符合 Linux `IFNAMSIZ`、路径限长且不越出工作目录、证书/私钥不被同一文件复用。危险开关 `-ignore-cert`/`-selfcert` 必须有显式授权闸门才允许进入渲染文本。

```python
# ligolo_lab_tool.py 第 3/12 段：配置校验与安全闸门
def is_lab_ipv4(text):
    """判断 IPv4 字面量是否仅属回环或 RFC1918 私网；不接受 0.0.0.0 与 multicast。"""
    try:
        addr = ipaddress.IPv4Address(text)
    except ipaddress.AddressValueError:
        return False
    # 0.0.0.0 是通配监听地址而非主机身份，不能作为 <PROXY_IP> 或 <PROXY_HOST>。
    return addr.is_loopback or addr.is_private


def check_lab_host(text):
    """校验 <PROXY_HOST> 是回环/私网 IPv4 或保留测试主机名；失败返回 False。"""
    if is_lab_ipv4(text):
        return True
    # 允许 localhost、localhost.localdomain 与 D02 保留测试域 lab.test 下的名字。
    return text.lower() in ("localhost", "localhost.localdomain", "lab.test")


def check_safe_path(text):
    """校验路径长度 ≤260、非空且不含 .. 越界片段；返回布尔值。"""
    if not isinstance(text, str) or not text or len(text) > MAX_PATH_LEN:
        return False
    # 拒绝空字节与父目录跳转，避免渲染命令越出靶场工作目录。
    if "\x00" in text or ".." in Path(text).parts:
        return False
    return True


def validate_config(cfg, args):
    """校验最终配置与危险开关闸门；返回归一化后的配置字典。

    输入 cfg 为四层合并结果，args 提供 --allow-unsafe-flag 等授权闸门。
    输出归一化字典；失败按类型分别退出 1（E_ARG）或 3（E_VERIFY）。
    """
    host = cfg.get("proxy_host")
    if not isinstance(host, str) or not check_lab_host(host):
        raise CardError(1, "E_ARG", "proxy_host must be loopback/private IPv4 or lab host")
    proxy_ip = cfg.get("proxy_ip")
    if not isinstance(proxy_ip, str) or not is_lab_ipv4(proxy_ip):
        raise CardError(1, "E_ARG", "proxy_ip must be loopback/private IPv4 literal")
    # 两个端口均须为非特权端口且不相等，避免 -laddr 与 -api-laddr 绑定冲突。
    for key in ("proxy_port", "api_port"):
        value = cfg.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not (1024 <= value <= 65535):
            raise CardError(1, "E_ARG", key + " must be uint16 in 1024..65535")
    if cfg["proxy_port"] == cfg["api_port"]:
        raise CardError(1, "E_ARG", "proxy_port and api_port must differ")
    # Linux IFNAMSIZ-1 = 15 字符；TUN 名不得含斜杠或点以外的特殊字符。
    ifname = cfg.get("ifname")
    if not isinstance(ifname, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,15}", ifname):
        raise CardError(1, "E_ARG", "ifname must match [A-Za-z0-9_-]{1,15}")
    # 证书与私钥为两个不同路径，且不能落入隐藏目录之外的非法路径。
    for key in ("proxy_cert", "proxy_key", "log_file"):
        if not check_safe_path(cfg.get(key)):
            raise CardError(1, "E_ARG", key + " path invalid")
    if cfg["proxy_cert"] == cfg["proxy_key"]:
        raise CardError(3, "E_VERIFY", "proxy_cert and proxy_key must be distinct files")
    # 日志级别与证书模式均为枚举；非法枚举按 D02 归 E_ARG（1）。
    if cfg.get("log_level") not in LOG_LEVELS:
        raise CardError(1, "E_ARG", "log_level not in DEBUG/INFO/WARN/ERROR")
    if cfg.get("ca_mode") not in CA_MODES:
        raise CardError(1, "E_ARG", "ca_mode must be selfsigned or testca")
    # route_cidr 必须是回环或私网网段，禁止 0.0.0.0/0 全量路由。
    try:
        net = ipaddress.IPv4Network(cfg.get("route_cidr"), strict=True)
    except (ipaddress.AddressValueError, ipaddress.NetmaskValueError, TypeError) as exc:
        raise CardError(1, "E_ARG", "route_cidr must be a strict IPv4 CIDR") from exc
    if not (net.is_loopback or net.is_private):
        raise CardError(1, "E_ARG", "route_cidr must stay inside loopback or RFC1918")
    # 危险开关必须为 bool，且须显式授权；selfcert 另需一次性实验标记。
    for key in ("ignore_cert", "selfcert"):
        if not isinstance(cfg.get(key), bool):
            raise CardError(3, "E_VERIFY", key + " must be boolean")
    if (cfg["ignore_cert"] or cfg["selfcert"]) and not args.allow_unsafe_flag:
        raise CardError(1, "E_ARG", "unsafe flags require --allow-unsafe-flag")
    if cfg["selfcert"] and not args.one_shot_experiment:
        raise CardError(1, "E_ARG", "selfcert requires --one-shot-experiment")
    return cfg
```
条件：见卡头前提；本段另要求 `<PROXY_HOST>`/`<PROXY_IP>`/`<CIDR>` 不指向公网；`--allow-unsafe-flag` 只用于隔离靶场受控实验。
检测/噪声：纯内存校验，无独立可观测行为，随主流程（配置加载）触发；拒绝项只写入 `fatal` 日志的 `err` 字段。

### 6. `ligolo_lab_tool.py` D02 JSON Lines 日志与脱敏

本段实现 D02 第 4 节固定字段与 0600 日志句柄：`emit` 过滤低于 `<LOG_LEVEL>` 的事件、截断超长 `msg`、对已知敏感片段做遮蔽；`--selftest` 与 `-` 强制写 `stderr`，不落盘。日志不读取也不打印 `<PROXY_KEY>` 内容。

```python
# ligolo_lab_tool.py 第 4/12 段：D02 JSON Lines 日志与脱敏
def utc_now():
    """返回 RFC 3339 UTC 毫秒时间戳（带 Z），供 D02 日志 ts 字段使用。"""
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (now.microsecond // 1000)


def scrub(text, secrets=()):
    """把已知敏感片段替换为 *** 并压成单行；返回可直接写入 msg/err 的字符串。"""
    clean = " ".join(str(text).split())
    # 脱敏仅针对运行期注入的敏感值；本卡不生成凭据，仍保留通用遮蔽能力。
    for secret in secrets:
        if secret:
            clean = clean.replace(secret, "***")
    return clean[:MAX_LOG_BYTES]


class JsonlLogger:
    """D02 第 4 节 JSON Lines 记录器；固定 9 个字段，可选字段不适用时省略。

    输入 target 为日志路径或 '-'（stderr），level 为 D02 日志级别。
    输出每行一个 ≤4 KiB 的 JSON 对象；失败时不抛出异常，避免掩盖主错误。
    """
    def __init__(self, target, level, secrets=()):
        self.level = level
        self.secrets = tuple(secrets)
        self.handle = None
        self.stderr_mode = (target == "-")
        if not self.stderr_mode:
            # 日志文件仅当前用户可读写；0600 用 os.open 原子创建。
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            self.handle = os.fdopen(fd, "a", encoding="utf-8")

    def add_secret(self, value):
        """登记运行期敏感片段，供 emit 输出前脱敏；无返回值。"""
        if isinstance(value, str) and value:
            self.secrets = self.secrets + (value,)

    def emit(self, level, event, rc, msg, err=None, remote_addr=None, bytes_=None, duration_ms=None):
        """写一条 D02 日志；低于 <LOG_LEVEL> 的事件直接跳过，不抛异常。"""
        rank = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
        if rank[level] < rank[self.level]:
            return
        # session_id 与 task_id 在本卡无会话上下文，按 D02 固定写空串。
        record = {
            "ts": utc_now(),
            "level": level,
            "component": COMPONENT,
            "event": event,
            "session_id": "",
            "task_id": "",
            "rc": int(rc),
            "msg": scrub(msg, self.secrets)[:256],
        }
        # 可选字段只在有值时加入，不写 null 占位（D02 4.1）。
        if err is not None:
            record["err"] = scrub(err, self.secrets)[:256]
        if remote_addr is not None:
            record["remote_addr"] = scrub(remote_addr, self.secrets)
        if bytes_ is not None:
            record["bytes"] = int(bytes_)
        if duration_ms is not None:
            record["duration_ms"] = int(duration_ms)
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        try:
            (sys.stderr if self.stderr_mode else self.handle).write(line)
        except OSError:
            # 日志写入失败不覆盖主流程错误，只在 stderr 留一行提示。
            sys.stderr.write("E_INTERNAL: jsonl write failed\n")

    def close(self):
        """关闭本程序自己打开的日志文件句柄；stderr 模式不关闭调用方 stderr。"""
        if self.handle is not None:
            self.handle.close()
            self.handle = None
```
条件：见卡头前提；本段另要求日志目录可写且调用方按 D02 第 4.3 节管理日志文件生命周期。
检测/噪声：本段只输出辅助工具自产 JSONL；`config.loaded` 与 `fatal` 不对应内核/系统遥测，不能当作隧道建立证据。

### 7. `ligolo_lab_tool.py` 证书命令渲染与离线证书核验

本段按 `ca_mode` 渲染清单行的 `openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30` 命令（自签或测试 CA）与 `chmod 600 <PROXY_KEY>`；`check_cert_files` 核对实际证书的 PEM 头、私钥 0600 权限、SAN 是否同时覆盖 `<PROXY_HOST>` 与 `<PROXY_IP>`，可选调用 OpenSSL 3.x 解析指纹。私钥内容从不读入或写入日志。

```python
# ligolo_lab_tool.py 第 5/12 段：证书命令渲染与离线证书核验
def render_cert_commands(cfg):
    """渲染 cert-commands.txt 文本；返回 UTF-8 字符串，不执行任何命令。

    输入 cfg 为已校验配置；输出含单行 openssl 命令、chmod 600 与核对命令。
    失败分支由上游 validate_config 保证占位符已受控。
    """
    host, ip = cfg["proxy_host"], cfg["proxy_ip"]
    cert, key = cfg["proxy_cert"], cfg["proxy_key"]
    lines = ["# cert-commands.txt：隔离靶场证书命令（R-C2X-106，按占位符替换后执行）",
             "# 所有示例仅使用回环/私网地址与自建测试证书；私钥不入库。"]
    if cfg["ca_mode"] == "selfsigned":
        # 清单行自签命令：EC P-256、-nodes 无口令、-days 30、SAN 含 DNS 与 IP。
        lines.append(
            'openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 '
            '-subj "/CN=%s" -addext "subjectAltName=DNS:%s,IP:%s" -keyout %s -out %s'
            % (host, host, ip, key, cert))
    else:
        # 测试 CA 模式：CA 私钥仅留离线签发目录，叶证书由 CSR 的 SAN 扩展签发。
        ca_dir = str(Path(cert).parent)
        lines.append(
            'openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 '
            '-subj "/CN=cskf-ligolo-lab-ca" -addext "basicConstraints=critical,CA:TRUE" '
            '-addext "keyUsage=critical,keyCertSign,cRLSign" '
            '-keyout %s/test-ca.key -out %s/test-ca.crt' % (ca_dir, ca_dir))
        lines.append('chmod 600 %s/test-ca.key' % ca_dir)
        lines.append(
            'openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes '
            '-subj "/CN=%s" -addext "subjectAltName=DNS:%s,IP:%s" '
            '-addext "extendedKeyUsage=serverAuth" -keyout %s -out %s/proxy.csr'
            % (host, host, ip, key, ca_dir))
        lines.append(
            'openssl x509 -req -in %s/proxy.csr -CA %s/test-ca.crt -CAkey %s/test-ca.key '
            '-CAcreateserial -days 30 -copy_extensions copy -out %s'
            % (ca_dir, ca_dir, ca_dir, cert))
        lines.append('openssl verify -CAfile %s/test-ca.crt -purpose sslserver %s' % (ca_dir, cert))
        lines.append('rm -f %s/proxy.csr' % ca_dir)
    # 清单行要求：私钥权限 0600；随后用 stat 与 openssl x509 核对。
    lines.append("chmod 600 %s" % key)
    lines.append("stat -c '%%a %%n' %s" % key)
    lines.append("openssl x509 -in %s -noout -subject -issuer -dates -fingerprint -sha256 -ext subjectAltName" % cert)
    return "\n".join(lines) + "\n"


def run_openssl(args_list):
    """带 20 秒护栏调用 openssl；返回 (returncode, stdout)，失败按 D02 归类。"""
    try:
        # 不传 shell=True，参数列表逐项传递，避免路径中的空格或元字符被解释。
        proc = subprocess.run(["openssl"] + args_list, capture_output=True, text=True,
                              timeout=SUBPROCESS_TIMEOUT, check=False)
    except subprocess.TimeoutExpired as exc:
        raise CardError(2, "E_TIMEOUT", "openssl timed out") from exc
    except OSError as exc:
        raise CardError(2, "E_INTERNAL", "openssl unavailable: %s" % type(exc).__name__) from exc
    return proc.returncode, proc.stdout + proc.stderr


def check_cert_files(cfg, openssl_check=False):
    """核对现有证书与私钥的格式、权限与 SAN；返回可写日志的安全摘要字典。

    输入 cfg 为已校验配置，openssl_check 控制是否调用外部 openssl 解析 SAN。
    输出仅含权限位、SAN 命中与证书指纹摘要；不返回私钥任何字节。
    失败：不存在归 E_NOT_FOUND（1），权限拒绝归 E_PERM（4），格式/权限/SAN 归 E_VERIFY（3）。
    """
    cert_path, key_path = Path(cfg["proxy_cert"]), Path(cfg["proxy_key"])
    try:
        cert_bytes = cert_path.read_bytes()
        key_bytes = key_path.read_bytes()
        key_mode = stat.S_IMODE(key_path.stat().st_mode)
    except FileNotFoundError as exc:
        raise CardError(1, "E_NOT_FOUND", "certificate or key file not found") from exc
    except PermissionError as exc:
        raise CardError(4, "E_PERM", "certificate or key read denied") from exc
    except OSError as exc:
        raise CardError(2, "E_INTERNAL", "certificate stat failed: %s" % type(exc).__name__) from exc
    # 只检查 PEM 起始标记；不解析、不记录私钥内容。
    if b"-----BEGIN CERTIFICATE-----" not in cert_bytes:
        raise CardError(3, "E_VERIFY", "proxy_cert is not PEM X.509")
    if not (b"-----BEGIN " + b"PRIVATE KEY-----" in key_bytes or
            b"-----BEGIN EC " + b"PRIVATE KEY-----" in key_bytes):
        raise CardError(3, "E_VERIFY", "proxy_key is not PEM private key")
    if key_mode != 0o600:
        # 清单行硬约束：私钥必须 0600，放宽即拒绝。
        raise CardError(3, "E_VERIFY", "proxy_key mode must be 0600")
    summary = {"key_mode": "600", "san_ok": False, "fingerprint": "",
               "cert_bytes": len(cert_bytes)}
    if not openssl_check:
        # 未启用 --openssl-check 时只完成格式与权限核验，SAN 状态留待外部命令确认。
        return summary
    rc, text = run_openssl(["x509", "-in", str(cert_path), "-noout",
                            "-subject", "-issuer", "-dates", "-fingerprint", "-sha256",
                            "-ext", "subjectAltName"])
    if rc != 0:
        raise CardError(3, "E_VERIFY", "openssl x509 parse failed")
    # SAN 必须分别包含 DNS:<PROXY_HOST> 与 IP:<PROXY_IP>，两项缺一即拒绝。
    need_dns = "DNS:" + cfg["proxy_host"]
    need_ip = "IP:" + cfg["proxy_ip"]
    summary["san_ok"] = (need_dns in text) and (need_ip in text)
    if not summary["san_ok"]:
        raise CardError(3, "E_VERIFY", "subjectAltName missing DNS or IP entry")
    for line in text.splitlines():
        if "Fingerprint=" in line:
            summary["fingerprint"] = line.strip()[:96]
    if cfg["ca_mode"] == "testca":
        ca_path = cert_path.parent / "test-ca.crt"
        if ca_path.is_file():
            rc, _ = run_openssl(["verify", "-CAfile", str(ca_path), "-purpose",
                                 "sslserver", str(cert_path)])
            if rc != 0:
                raise CardError(3, "E_VERIFY", "test CA chain verification failed")
    return summary
```
条件：见卡头前提；`--verify-cert` 与 `--openssl-check` 另需 OpenSSL 3.x 在 `PATH` 中且证书/私钥已由 `certgen.sh` 或等效命令生成。
检测/噪声：读取证书与私钥只产生本地文件访问；`cert.checked` 日志只记权限位、SAN 命中与指纹前缀，不出现私钥内容。

### 8. `ligolo_lab_tool.py` 代理端命令与 systemd 单元策略断言

本段渲染清单行的 `ligolo-proxy -laddr 0.0.0.0:<PROXY_PORT> -api-laddr 127.0.0.1:<API_PORT> -certfile <PROXY_CERT> -keyfile <PROXY_KEY> -tun <IFNAME> -nobanner` 与对应的 systemd 单元文本，并断言管理 API 只绑回环、证书参数齐全、TUN 能力边界完整。拒绝把 `-api-laddr` 改为非回环地址或省略证书参数。

```python
# ligolo_lab_tool.py 第 6/12 段：代理端命令与 systemd 单元策略断言
def render_proxy_command(cfg):
    """渲染代理端单行启动命令；返回字符串，不启动进程。"""
    # -laddr 监听数据面；-api-laddr 固定回环管理面；两者端口由校验保证不同。
    return ("ligolo-proxy -laddr 0.0.0.0:%d -api-laddr 127.0.0.1:%d "
            "-certfile %s -keyfile %s -tun %s -nobanner"
            % (cfg["proxy_port"], cfg["api_port"], cfg["proxy_cert"],
               cfg["proxy_key"], cfg["ifname"]))


def render_unit_text(cfg):
    """用已校验配置渲染完整 ligolo-proxy.service 文本；返回 UTF-8 字符串。"""
    # 单元模板与第 2 节单文件模板一致，仅替换尖括号占位符。
    return """# ligolo-proxy.service：隔离靶场代理端服务（由 --render 生成）
[Unit]
Description=CSKF Lab ligolo-ng Proxy (isolated lab only)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/local/bin/ligolo-proxy -laddr 0.0.0.0:%(proxy_port)d -api-laddr 127.0.0.1:%(api_port)d -certfile %(proxy_cert)s -keyfile %(proxy_key)s -tun %(ifname)s -nobanner
CapabilityBoundingSet=CAP_NET_ADMIN
AmbientCapabilities=CAP_NET_ADMIN
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
Restart=on-failure
RestartSec=5
StandardOutput=journal
StandardError=journal
SyslogIdentifier=ligolo-proxy

[Install]
WantedBy=multi-user.target
""" % cfg


def check_proxy_policy(cfg, command, unit_text):
    """断言代理命令与单元符合回环 API、证书固定与最小能力约束；失败退出 3。"""
    api_flag = "-api-laddr 127.0.0.1:%d" % cfg["api_port"]
    if api_flag not in command or api_flag not in unit_text:
        # API 只能绑回环；出现 0.0.0.0 或靶场网卡地址即视为暴露面扩大。
        raise CardError(3, "E_VERIFY", "API must bind loopback only")
    if "-laddr 0.0.0.0:%d" % cfg["proxy_port"] not in command:
        raise CardError(3, "E_VERIFY", "proxy listener flag missing")
    # 证书与私钥参数必须成对出现，且不得混入 -selfcert（代理端固定服务端身份）。
    for token in ("-certfile " + cfg["proxy_cert"], "-keyfile " + cfg["proxy_key"],
                  "-tun " + cfg["ifname"], "-nobanner"):
        if token not in command:
            raise CardError(3, "E_VERIFY", "required proxy flag missing")
    if "-selfcert" in command or "-ignore-cert" in command:
        raise CardError(3, "E_VERIFY", "proxy command must not carry agent-only flags")
    # 创建 TUN 的能力约束：仅 CAP_NET_ADMIN，且不允许提权与家目录/临时目录访问。
    for directive in ("AmbientCapabilities=CAP_NET_ADMIN",
                      "CapabilityBoundingSet=CAP_NET_ADMIN",
                      "NoNewPrivileges=true", "ProtectSystem=strict",
                      "StandardOutput=journal", "StandardError=journal"):
        if directive not in unit_text:
            raise CardError(3, "E_VERIFY", "unit hardening directive missing")
    return True
```
条件：见卡头前提；本段另需部署路径 `/usr/local/bin/ligolo-proxy` 已按 SHA-256 核对，systemd 245+ 支持所列加固指令。
检测/噪声：本段仅生成文本与内存断言，无独立进程行为；部署后由 systemd 与代理端 journald 产生 `Agent joined`/`Starting tunnel` 等可观测日志。

### 9. `ligolo_lab_tool.py` agent 命令与危险开关闸门

本段渲染清单行的 `ligolo-agent -connect <PROXY_HOST>:<PROXY_PORT> -retry` 及仅隔离靶场允许的 `-ignore-cert`/`-selfcert` 分支，输出 0600 的 `agent.env` 记录信任模式。静态断言禁止 `testca` 模式与跳过校验的开关并存，并提醒 `-selfcert` 重启会换证书、破坏稳定指纹。

```python
# ligolo_lab_tool.py 第 7/12 段：agent 命令与危险开关闸门
def render_agent_command(cfg):
    """渲染 agent 单行命令；返回字符串，不连接任何主机。"""
    # 默认路径：靶场已安装测试 CA，由系统信任库与 SAN 固定服务端身份。
    parts = ["ligolo-agent", "-connect", "%s:%d" % (cfg["proxy_host"], cfg["proxy_port"]),
             "-retry"]
    # 仅自签证书未入信任库时才在隔离靶场加 -ignore-cert。
    if cfg["ignore_cert"]:
        parts.append("-ignore-cert")
    # -selfcert 仅一次性实验；重启 agent 会换证书，破坏稳定指纹关联。
    if cfg["selfcert"]:
        parts.append("-selfcert")
    return " ".join(parts)


def render_agent_env(cfg):
    """渲染 agent.env（0600）；只含非敏感地址、端口与信任模式说明。"""
    trust = "test-ca-in-system-store"
    if cfg["ignore_cert"]:
        trust = "ignore-cert (lab only, no server identity pinning)"
    if cfg["selfcert"]:
        trust = "selfcert (one-shot experiment, fingerprint changes on restart)"
    # 文件中不含令牌或私钥；信任导入提示仅作文档，不由工具执行。
    return ("# agent.env：隔离靶场 agent 配置摘要（R-C2X-106）\n"
            "CSKF_PROXY_HOST=%s\n"
            "CSKF_PROXY_IP=%s\n"
            "CSKF_PROXY_PORT=%d\n"
            "LIGOLO_AGENT_CMD=%s\n"
            "LIGOLO_TRUST_MODE=%s\n"
            "# testca 模式需先把测试 CA 公钥导入 agent 靶场系统信任库并执行 update-ca-certificates。\n"
            % (cfg["proxy_host"], cfg["proxy_ip"], cfg["proxy_port"],
               render_agent_command(cfg), trust))


def check_agent_policy(cfg):
    """断言 CA 信任模式与危险开关不矛盾；返回布尔值。"""
    if cfg["ignore_cert"] and cfg["selfcert"]:
        # 两个开关同时出现既跳过服务端校验又更换自身证书，实验语义不可归因。
        raise CardError(1, "E_ARG", "ignore_cert and selfcert are mutually exclusive")
    if cfg["ca_mode"] == "testca" and (cfg["ignore_cert"] or cfg["selfcert"]):
        # 已使用测试 CA 时不应再跳过校验或更换 agent 证书。
        raise CardError(1, "E_ARG", "testca mode cannot combine with unsafe flags")
    cmd = render_agent_command(cfg)
    if "-retry" not in cmd or "-connect %s:%d" % (cfg["proxy_host"], cfg["proxy_port"]) not in cmd:
        raise CardError(3, "E_VERIFY", "agent command missing connect or retry")
    return True
```
条件：见卡头前提；`-ignore-cert` 与 `-selfcert` 另需 `--allow-unsafe-flag`，`-selfcert` 还须 `--one-shot-experiment`；`testca` 信任依赖 agent 靶场系统信任库。
检测/噪声：本段不发起连接；`-retry` 的运行态表现是周期性 TLS ClientHello 与重连脉冲，`-selfcert` 会使 agent 证书指纹在重启后变化（见「对应检测观测」）。

### 10. `ligolo_lab_tool.py` 代理控制台命令序列与顺序断言

本段渲染 `console.txt`，把清单行 `session`、`ifcreate`、`route_add`、 `tunnel_start` 固化为有序文本，并把 `<CIDR>` 填入已校验的靶场网段。`check_console_order` 逐行提取非注释命令，防止顺序颠倒或出现 `0.0.0.0/0` 全量路由。

```python
# ligolo_lab_tool.py 第 8/12 段：代理控制台命令序列与顺序断言
def render_console_sequence(cfg):
    """渲染 console.txt 文本；返回 UTF-8 字符串，不登录代理控制台。"""
    lines = [
        "# console.txt：代理控制台命令顺序（R-C2X-106，仅隔离靶场）",
        "# 通过本机 127.0.0.1:%d 的代理控制台依次执行。" % cfg["api_port"],
        "# <session_id> 由 session 输出的实际会话标识替换，不写真实主机名。",
        "session",
        "ifcreate",
        "route_add %s" % cfg["route_cidr"],
        "tunnel_start",
        "# 观测：ip link show %s；ss -lntp；journalctl -u ligolo-proxy.service" % cfg["ifname"],
    ]
    return "\n".join(lines) + "\n"


def check_console_order(text):
    """断言控制台命令按 CONSOLE_STEPS 顺序出现且路由限靶场网段；失败退出 3。"""
    commands = []
    for raw in text.splitlines():
        # 跳过空行与 # 注释行，只提取实际命令首词及参数。
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        commands.append(line.split())
    got = tuple(tokens[0] for tokens in commands if tokens)
    if got != CONSOLE_STEPS:
        # 顺序错误会导致 ifcreate/route_add/tunnel_start 缺少前置会话或接口。
        raise CardError(3, "E_VERIFY", "console command order mismatch")
    route_args = [tokens for tokens in commands if tokens and tokens[0] == "route_add"][0]
    if len(route_args) != 2:
        raise CardError(3, "E_VERIFY", "route_add requires exactly one CIDR")
    try:
        net = ipaddress.IPv4Network(route_args[1], strict=True)
    except (ipaddress.AddressValueError, ipaddress.NetmaskValueError) as exc:
        raise CardError(3, "E_VERIFY", "route_add CIDR invalid") from exc
    if not (net.is_loopback or net.is_private):
        # 防止模板渲染出 0.0.0.0/0 把主机全部流量引入 TUN。
        raise CardError(3, "E_VERIFY", "route_add CIDR must stay inside lab ranges")
    return True
```
条件：见卡头前提；本段另要求操作者已在代理控制台 `session` 输出中确认目标会话确属本靶场 agent，且 `<CIDR>` 为靶场隔离网段。
检测/噪声：本段只生成文本；运行 `ifcreate`/`tunnel_start` 时由内核与代理端产生 `ip link` 新增 `<IFNAME>`、`tun` 创建日志及 `Starting tunnel` 记录。

### 11. `ligolo_lab_tool.py` 检测观测清单与离线目录渲染

本段把交接行要求的检测信号固化为常量表，渲染 `detection.txt` 供防守方对照（端口、证书、TUN、进程与原生日志），并断言 T1572 与 T1573.002 均已回填。渲染结果不含占位符，也不是实测告警，具体规则名与阈值需按传感器版本回填。

```python
# ligolo_lab_tool.py 第 9/12 段：检测观测清单与离线目录渲染
# 常量表按交接行 R-C2X-106 列出五类信号；仅作教学映射，不生成检测规则。
DETECTION_ITEMS = (
    ("net.tls.persistent", "到代理端口的持久 TLS 与 -retry 重连脉冲",
     "ss -antp；Zeek conn.log/ssl.log；Suricata eve.json", "T1572、T1573.002"),
    ("net.cert.selfsigned", "叶证书为自签或私有/测试 CA 签发，SAN 固定服务端身份",
     "openssl x509 -fingerprint -sha256；TLS 传感器证书字段", "T1573.002"),
    ("host.tun.interface", "ip link 新增 TUN 接口与内核 tun 创建日志",
     "ip link show；journalctl -k；dmesg", "T1572"),
    ("host.process", "ligolo-proxy / ligolo-agent 进程与命令行",
     "ps -eo user,pid,comm,args；auditd EXECVE", "T1572"),
    ("log.native", "代理端 Agent joined 与 Starting tunnel 日志",
     "journalctl -u ligolo-proxy.service；终端 stdout", "T1572"),
)


def render_detection_notes(cfg):
    """渲染 detection.txt；返回 UTF-8 字符串，把本卡具体值代入观测描述。"""
    lines = ["# detection.txt：ligolo-ng 0.9.x 隔离靶场检测观测对照（R-C2X-106）",
             "# 以下为教学映射，不是实测告警；规则名与阈值写卡时回填。",
             "# 代理端口=%d（常见 11601）；API 回环端口=%d；TUN=%s；证书=%s"
             % (cfg["proxy_port"], cfg["api_port"], cfg["ifname"], cfg["proxy_cert"])]
    # 逐条输出信号、观测来源与 ATT&CK 编号，便于防守方核对采集前提。
    for ident, signal, source, technique in DETECTION_ITEMS:
        lines.append("%s | %s | %s | %s" % (ident, signal, source, technique))
    return "\n".join(lines) + "\n"


def check_detection_catalog():
    """断言检测清单包含交接行要求的 T1572 与 T1573.002；失败退出 3。"""
    joined = " ".join(item[3] for item in DETECTION_ITEMS)
    if "T1572" not in joined or "T1573.002" not in joined:
        raise CardError(3, "E_VERIFY", "detection catalog missing required ATT&CK IDs")
    if len(DETECTION_ITEMS) < 5:
        raise CardError(3, "E_VERIFY", "detection catalog incomplete")
    return True
```
条件：见卡头前提；本段纯离线数据处理，无系统与网络依赖。
检测/噪声：本段不产生独立可观测行为，随主流程（自检/渲染）触发；`detection.txt` 中的命令只是给读者的观测入口，工具不执行它们。

### 12. `ligolo_lab_tool.py` 离线自检模式

本段实现 `--selftest`：在内存中用已校验配置渲染全部文本并跑完所有策略断言，不创建文件、不调用子进程、不建立网络连接；`selftest.ok` 中的 `bytes` 为通过的检查组数，不是流量字节数。任何断言失败都经 `CardError` 归 D02 退出码。

```python
# ligolo_lab_tool.py 第 10/12 段：离线自检模式
PLACEHOLDER_RE = re.compile(r"<[A-Z_]+>")


def check_no_placeholders(text, label):
    """断言非注释行不含未替换的 <...> 占位符；失败归 E_VERIFY（3）。"""
    for line in text.splitlines():
        stripped = line.strip()
        # 注释行中的 <session_id> 等说明文字允许保留，不参与替换检查。
        if not stripped or stripped.startswith("#"):
            continue
        if PLACEHOLDER_RE.search(stripped):
            raise CardError(3, "E_VERIFY", "unreplaced placeholder in " + label)
    return True


def build_all_texts(cfg):
    """在内存中生成全部渲染文本；返回文件名到 UTF-8 字符串的字典。

    输入 cfg 为已校验配置；输出不触碰磁盘，供 --selftest 与 --render 共用。
    """
    proxy_command = render_proxy_command(cfg)
    unit_text = render_unit_text(cfg)
    return {
        "cert-commands.txt": render_cert_commands(cfg),
        "ligolo-proxy.service": unit_text,
        "proxy-command.txt": proxy_command + "\n",
        "agent.env": render_agent_env(cfg),
        "console.txt": render_console_sequence(cfg),
        "detection.txt": render_detection_notes(cfg),
    }


def run_selftest(cfg, logger):
    """执行纯离线内存自检并返回 0；不写文件、不调用 openssl 或 ligolo-ng。"""
    texts = build_all_texts(cfg)
    # 逐项核对代理回环 API、agent 开关、控制台顺序、检测目录与占位符残留。
    check_proxy_policy(cfg, render_proxy_command(cfg), texts["ligolo-proxy.service"])
    check_agent_policy(cfg)
    check_console_order(texts["console.txt"])
    check_detection_catalog()
    for name, content in texts.items():
        check_no_placeholders(content, name)
    # --selftest 不允许危险开关进入渲染文本，避免自检误把不安全配置当基线。
    if cfg["ignore_cert"] or cfg["selfcert"]:
        raise CardError(1, "E_ARG", "selftest baseline must not use unsafe flags")
    groups = 7
    logger.emit("INFO", "selftest.ok", rc=0,
                msg="offline command and policy checks passed", bytes_=groups)
    print("selftest ok: groups=%d files=%d no_network=1 no_write=1" % (groups, len(texts)))
    return 0
```
条件：见卡头前提；`--selftest` 强制将日志写 `stderr`，不创建 `<LOG_FILE>`，不需要 root 或 ligolo-ng 二进制。
检测/噪声：自检只产生本进程 stdout 摘要与 `stderr` 上的 JSONL，不产生 TUN、监听端口或 TLS 连接。

### 13. `ligolo_lab_tool.py` 暂存目录渲染

本段实现 `--render`：先在内存完成全部文本构建、占位符与策略断言，再以 0700 创建目标暂存目录并用临时文件 + `os.replace` 原子写出每个 0600 文件；拒绝把暂存目录指向 `/`、`/etc`、`/usr` 等系统路径。渲染出的命令文本需由操作者在隔离靶场自行复核后执行。

```python
# ligolo_lab_tool.py 第 11/12 段：暂存目录渲染
SYSTEM_DIRS = frozenset(("/", "/etc", "/usr", "/var", "/bin", "/sbin",
                         "/lib", "/lib64", "/boot", "/proc", "/sys", "/dev"))


def check_out_dir(out_dir):
    """校验暂存目录参数；返回 pathlib.Path，失败归 E_ARG（1）。"""
    if not out_dir or not check_safe_path(out_dir):
        raise CardError(1, "E_ARG", "--render requires a safe --out-dir")
    target = Path(out_dir).resolve()
    # 防止误把配置或证书命令渲染到系统目录与家目录之外的敏感位置。
    if str(target) in SYSTEM_DIRS:
        raise CardError(1, "E_ARG", "refusing system directory as staging dir")
    return target


def write_staging(out_dir, texts):
    """原子写出暂存文件（全部 0600）；返回总字节数。"""
    out_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    total = 0
    for name, content in texts.items():
        data = content.encode("utf-8")
        # 同目录临时文件 + os.replace 保证不会留下半写文件。
        fd, tmp_name = tempfile.mkstemp(prefix=".cskf-", dir=str(out_dir))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.chmod(tmp_name, 0o600)
            os.replace(tmp_name, str(out_dir / name))
        except Exception:
            # 写出失败时清理临时文件，避免暂存目录残留半截内容。
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        total += len(data)
    return total


def run_render(cfg, args, logger):
    """执行渲染模式并返回 0；不执行渲染出的任何命令。"""
    target = check_out_dir(args.out_dir)
    texts = build_all_texts(cfg)
    # 与自检共用同一套策略断言，确保渲染结果与离线路线一致。
    check_proxy_policy(cfg, render_proxy_command(cfg), texts["ligolo-proxy.service"])
    check_agent_policy(cfg)
    check_console_order(texts["console.txt"])
    check_detection_catalog()
    for name, content in texts.items():
        check_no_placeholders(content, name)
    total = write_staging(target, texts)
    logger.emit("INFO", "render.done", rc=0,
                msg="staging files rendered; no automatic execution", bytes_=total)
    print("render ok: files=%d mode=0600 dir=%s" % (len(texts), target.name))
    return 0
```
条件：见卡头前提；本段另需 `--out-dir` 指向可写的隔离靶场本地目录，且危险开关已通过 `--allow-unsafe-flag` 授权。
检测/噪声：只产生本地 0600 文本文件的创建与重命名，auditd 监控暂存目录时可见；不产生监听端口、TUN 或网络流量。

### 14. `ligolo_lab_tool.py` 入口、模式分发与退出码映射

本段把三种模式分发到对应函数，统一处理 `CardError` 与未预期异常，按 D02 第 5.1 节把退出码限制在 0–4。logger 尚未建成时以 `stderr` 兜底写一条 D02 JSONL，确保失败分支也有可解析记录；`finally` 仅关闭本程序打开的句柄。

```python
# ligolo_lab_tool.py 第 12/12 段：入口、模式分发与退出码映射
def emit_fallback(err_text, code, secrets=()):
    """logger 未建成时用 stderr 兜底输出一条 D02 JSONL；无返回值。"""
    fallback = JsonlLogger("-", "DEBUG", secrets)
    fallback.emit("ERROR", "fatal", rc=code, msg="lab tool aborted", err=err_text)
    fallback.close()


def main(argv):
    """程序入口：合并配置、校验、执行单一模式并映射 D02 退出码 0-4。

    输入 argv 为不含脚本名的参数列表；输出 stdout 摘要与 D02 JSONL 日志。
    失败：CardError 按其 code 返回；未预期异常归 E_INTERNAL（退出码 2）。
    """
    logger = None
    known_secrets = []
    try:
        # 第一至四层配置合并与类型校验；参数错在此阶段即被拦截。
        merged, unknown, args = merge_config(argv)
        cfg = validate_config(merged, args)
        # --selftest 强制写 stderr，不创建 <LOG_FILE>。
        log_target = "-" if args.selftest else cfg["log_file"]
        logger = JsonlLogger(log_target, cfg["log_level"], known_secrets)
        # 未知 JSON 字段按 D02 只记一次 WARN 与数量，不打印字段名或字段值。
        if unknown:
            logger.emit("WARN", "config.unknown_fields", rc=0,
                        msg="unknown JSON config fields ignored", bytes_=len(unknown))
        # config.loaded 只记非敏感地址、端口与接口名，不输出证书或私钥内容。
        logger.emit("INFO", "config.loaded", rc=0,
                    msg="lab configuration validated proxy=%s:%d api=127.0.0.1:%d tun=%s"
                        % (cfg["proxy_host"], cfg["proxy_port"], cfg["api_port"], cfg["ifname"]),
                    remote_addr="127.0.0.1:%d" % cfg["proxy_port"])
        if args.selftest:
            return run_selftest(cfg, logger)
        if args.verify_cert:
            # 证书核验模式：检查 PEM、0600 权限与（可选）SAN 与测试 CA 链。
            summary = check_cert_files(cfg, openssl_check=args.openssl_check)
            logger.emit("INFO", "verify.ok", rc=0,
                        msg="certificate and key checks passed; key_mode=%s san_ok=%d"
                            % (summary["key_mode"], int(summary["san_ok"])),
                        bytes_=summary["cert_bytes"])
            print("verify ok: key_mode=%s san_ok=%d" % (summary["key_mode"], int(summary["san_ok"])))
            return 0
        return run_render(cfg, args, logger)
    except CardError as exc:
        # 受控错误优先写进已打开的 logger；否则用 stderr 兜底。
        err_text = "%s: %s" % (exc.short, scrub(exc.detail, tuple(known_secrets), 220))
        if logger is not None:
            logger.emit("ERROR", "fatal", rc=exc.code, msg="lab tool aborted", err=err_text)
        else:
            emit_fallback(err_text, exc.code, tuple(known_secrets))
        return exc.code if 0 <= exc.code <= 4 else 2
    except Exception as exc:
        # 未预期异常只记录异常类名，不拼 str(exc)（其中可能含路径或敏感片段）。
        err_text = "E_INTERNAL: unexpected %s" % type(exc).__name__
        if logger is not None:
            logger.emit("ERROR", "fatal", rc=2, msg="lab tool aborted", err=err_text)
        else:
            emit_fallback(err_text, 2, tuple(known_secrets))
        return 2
    finally:
        # 无论成功或异常，最后关闭本程序自己打开的日志文件句柄。
        if logger is not None:
            logger.close()


# 模块被导入时不执行配置读取或文件写入；直接运行时把 main 返回值交给操作系统退出码。
if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；命令行参数传参约定为 `main(sys.argv[1:])`（不含脚本名）；同一进程内多次调用 `main` 时每次自行关闭文件句柄。
检测/噪声：`main` 是进程退出码的唯一出口；`--help` 由 argparse 的 `SystemExit(0)` 处理，非法参数走 `CardError(1, E_ARG)` 而非 Python 默认退出码 2。

## 预期行为与失败分支

隔离靶场标准路径：① 在自建签发目录执行 `bash certgen.sh`（默认 `ca_mode=selfsigned` 生成 P-256 自签证书与 0600 私钥，或设 `CSKF_CA_MODE=testca` 生成测试 CA 签发的代理证书），用 `openssl x509 -noout -subject -issuer -dates -fingerprint -sha256 -ext subjectAltName` 核对 CN/SAN/指纹；② 把 `<PROXY_CERT>` 与 `<PROXY_KEY>` 放到代理端可读路径（私钥 0600），确认 `127.0.0.1:<API_PORT>` 与 `0.0.0.0:<PROXY_PORT>` 未被占用，按渲染的 `ligolo-proxy.service` 或单行命令启动代理；③ 若用测试 CA，先在 agent 靶场安装测试 CA 公钥并运行 `update-ca-certificates`，再运行 `ligolo-agent -connect <PROXY_HOST>:<PROXY_PORT> -retry`；只有自签证书未入信任库且确属隔离靶场时才加 `-ignore-cert`；④ 在 `127.0.0.1:<API_PORT>` 控制台依次执行 `session`、`ifcreate`、`route_add <CIDR>`、`tunnel_start`；⑤ 用 `ip link show <IFNAME>`、`ss -lntp`、`journalctl -u ligolo-proxy.service` 与 `ps -eo user,pid,comm,args` 交叉验证。

| 情况 | 预期行为与可观察现象 | 辅助工具退出码 / 服务状态 | 短码 / 关键线索 |
| --- | --- | --- | --- |
| `--help` | 打印用法后退出 0，不读 JSON、不写文件、不建连接 | 0 | `E_OK`（无 JSONL 输出） |
| `--selftest` | 用内存合成路径完成全部渲染与策略断言，stdout 输出 `selftest ok: groups=7 files=6 no_network=1 no_write=1`；日志写 `stderr` 不建 `<LOG_FILE>` | 0 | `E_OK`（`selftest.ok`） |
| `--verify-cert --openssl-check` | 证书为 PEM X.509、私钥为 PEM 且 0600、SAN 同时含 `DNS:<PROXY_HOST>` 与 `IP:<PROXY_IP>`；`testca` 模式若同目录有 `test-ca.crt` 还验链；stdout `verify ok: key_mode=600 san_ok=1` | 0 | `E_OK`（`verify.ok`）；不证明 agent 已连通 |
| `--render --out-dir <本地暂存目录>` | 原子写出 6 个 0600 文本文件（含 `cert-commands.txt`、`ligolo-proxy.service`、`agent.env`、`console.txt`、`detection.txt`）；不执行其中任何命令 | 0 | `E_OK`（`render.done`）；系统根目录被拒绝 |
| 端到端正常链路（回环模式） | 代理端 `ligolo-proxy` 监听 `0.0.0.0:<PROXY_PORT>` 与 `127.0.0.1:<API_PORT>`，`ip link` 新增 `<IFNAME>`（`tun` 类型）；agent 建立持久 TLS 长连接；代理端日志出现 `Agent joined`，控制台 `tunnel_start` 后出现 `Starting tunnel` | ligolo-proxy / ligolo-agent 持续运行 | ESTABLISHED 长连接、TUN 新增、两类原生日志关键字 |
| 证书 CN 正确但 SAN 缺 `IP:<PROXY_IP>` | agent 用 IP 字面量 `-connect` 时 Go TLS 报主机名不匹配（`x509` / `certificate` / `name` 相关提示），握手失败；`-retry` 下周期性重试，不出现 `Agent joined` | 代理端进程存活，无会话加入 | 离线 `openssl x509 -ext subjectAltName` 先定位；SAN 必须是 `IP:` 类型 |
| 代理证书用测试 CA 签发但 agent 未导入 CA | 同证书链不受信任导致握手失败；agent 按 `-retry` 重连；把测试 CA 导入系统信任库并 `update-ca-certificates` 后恢复 | 无会话与隧道 | `openssl verify -CAfile <测试CA> <PROXY_CERT>` 可离线证链；导入前失败属预期 |
| 自签证书未入信任库且加 `-ignore-cert` | 握手跳过服务端证书校验，会话可建立；失去服务端身份固定，须用证书 SHA-256 指纹核对对端证书；仅隔离靶场允许 | 会话可建立 | 检测侧表现为自签/私有 CA 证书 + 持久 TLS；`--allow-unsafe-flag` 闸门限制渲染 |
| `-selfcert` 用于 agent 一次性实验 | agent 使用自签客户端证书；重启后证书变化，稳定指纹关联断裂，不能作为持续会话基线 | 一次性实验后需清理 | 与 `-ignore-cert` 互斥；需 `--allow-unsafe-flag --one-shot-experiment` 才允许渲染 |
| `<API_PORT>` 与 `<PROXY_PORT>` 相同 | 代理端 `-api-laddr` 与 `-laddr` 争用端口，`bind: address already in use`；辅助工具在 `validate_config` 阶段即拒绝（退出 1） | 原生代理端非零退出 / 辅助工具退出 1 | `E_ARG`；`ss -lntup` 查占用进程 |
| `-api-laddr` 改绑 `0.0.0.0` 或靶场网卡 | 控制台 API 暴露到非回环地址，属于暴露面扩大；辅助工具 `check_proxy_policy` 断言失败（退出 3） | 辅助工具退出 3；运行时须靠防火墙阻断 | `E_VERIFY`；`ss -lntp` 核对监听地址 |
| 代理端无 root 且无 `CAP_NET_ADMIN` | `-tun <IFNAME>` 创建 TUN 失败（`operation not permitted` / `permission denied`），代理端无法完成接口初始化；systemd 单元缺 `AmbientCapabilities=CAP_NET_ADMIN` 时同理 | 代理端非零退出或 systemd `failed` | `E_PERM`（4）语义；`journalctl -k` 可见 tun 权限拒绝 |
| `<PROXY_KEY>` 权限非 0600 | 辅助工具 `--verify-cert` 退出 3；运行时代理端若以降权用户读取可能失败，且私钥暴露面不合格 | 辅助工具退出 3 | `E_VERIFY`；`stat -c '%a %n' <PROXY_KEY>` 复核 |
| 控制台顺序颠倒或 `route_add` 用 `0.0.0.0/0` | `check_console_order` 退出 3；运行时先 `route_add` 后 `ifcreate` 或跳过 `session` 会报错，`0.0.0.0/0` 会把主机全部流量引入 TUN | 辅助工具退出 3 / 控制台报错 | `E_VERIFY`；`ip route` 核对靶场网段路由 |
| `ligolo-agent` 未带 `-retry` 且代理端暂不可达 | agent 连接失败即退出，不产生重连脉冲；加上 `-retry` 后才出现周期 TLS 握手与重连 | agent 退出码非 0 或持续重试 | 连接脉冲是「持久 TLS + 重连」检测特征 |
| 纯回环单机实验看不到外部探针流量 | 连接只经过 `lo` 接口，交换机镜像口与仅监听 `FORWARD` 链的规则均看不到；须在端点 `lo` 抓包或依赖端点遥测 | 不影响隧道功能 | 回环实验盲区，不能据此推断无 TLS |

## 对应检测观测

以下观测按库内 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[自签测试CA与校验](../transport/自签测试CA与校验.md)、[Linux 审计日志](../../../../Linux/审计日志/README.md) 与 [日志与内核消息](../../../../Linux/操作命令卡/日志与内核消息.md) 整理。本卡证据状态为 `文档核对`，未在实机采集这些事件；字段名以目标发行版与 Zeek/Suricata/auditd 版本及采集配置为准，专用检测规则名与阈值一律**写卡时回填**，不编造现成规则编号。

- **到代理端口的持久 TLS 与 `-retry` 重连（核心网络面）**：agent 主动向 `<PROXY_HOST>:<PROXY_PORT>`（常见 `11601`）发起 TLS 长连接，成功时表现为单条持续时间长、字节数随隧道流量增长的 ESTABLISHED 连接；`-retry` 在服务端暂不可达或断线后产生周期性 TLS ClientHello 与连接脉冲。端点侧用 `ss -antp`（agent 主机）与 `ss -lntp`（代理主机）关联进程；流量侧用 `conntrack`、Zeek `conn.log`（`id.orig_h`、`id.resp_h`、`id.resp_p`、`duration`、`orig_bytes`、`resp_bytes`）与 `ssl.log`（若非标端口被识别为 TLS）、Suricata `eve.json` 的 `tls` 记录观察。纯回环单机实验只经过 `lo`，外部探针看不到，须在端点 `lo` 抓包或靠端点遥测。非标端口上的 TLS 在部分 Zeek 配置下不会产出 `ssl.log`，应结合 `conn.log` 与端口配置判断。Linux 默认无 Sysmon（Windows Event ID 1/3 不可直接套用）；若部署 Sysmon for Linux 才对应 Event ID 1（ProcessCreate）与 3（NetworkConnect，需核对回环过滤配置）。
- **自签/私有 CA 证书与稳定指纹**：代理端证书由自建测试 CA 签发或直接自签（`openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256`），SAN 含 `DNS:<PROXY_HOST>` 与 `IP:<PROXY_IP>`，有效期 30 天；TLS 1.2 可在被动抓包中直接看到叶证书主体、签发者与 SHA-256 指纹，TLS 1.3 时服务端 `Certificate` 消息位于加密握手段，被动传感器看不到证书明文，只能依赖端点侧 `openssl x509 -fingerprint -sha256` 或主动校验记录。使用 `-ignore-cert` 时客户端不校验证书，服务端身份固定失效；使用 `-selfcert` 时 agent 重启会更换证书，稳定指纹关联断裂。证书指纹本身的哈希值不是恶意判据，须与「私有/自签签发者 + 非标端口 + 持久连接 + 进程名」组合判断。
- **TUN 接口与内核创建日志（主机网络配置面）**：代理端 `-tun <IFNAME>` 创建后，`ip link show <IFNAME>` 与 `ip -d link show dev <IFNAME>` 显示 TUN 类型接口，`ip route` 出现经 `route_add <CIDR>` 写入、指向该接口的靶场网段路由；内核 `tun` 设备创建记录在 `journalctl -k`/`dmesg` 中（具体文本随内核版本与日志级别变化）。启用 auditd 时，对网络配置系统调用（如 `ioctl(TUNSETIFF)`、`RTM_NEWROUTE`）的审计可关联进程与 `auid`；前提是按发行版加载相应规则（`auditctl -l` 核对），未开 auditd 只能靠 `ip link`、FIM 与进程快照得到结果差异。TUN 接口也是 VPN、容器网络与合法隧道的常见组件，须结合进程名与会话日志区分。
- **`ligolo-proxy`/`ligolo-agent` 进程与命令行**：`ps -eo user,comm,args`（或 `ps -eo user,pid,comm,args`）可看到 `ligolo-proxy` 的 `-laddr`、`-api-laddr 127.0.0.1:<API_PORT>`、`-certfile <PROXY_CERT>`、`-keyfile <PROXY_KEY>`、`-tun <IFNAME>`、`-nobanner` 与 `ligolo-agent` 的 `-connect <PROXY_HOST>:<PROXY_PORT>`、`-retry`；本卡命令行不含私钥内容、令牌或真实主机地址。若发现 `-api-laddr` 绑非回环、命令行出现 `-ignore-cert` 或 `-selfcert`，属于偏离本卡基线的告警点。auditd `type=EXECVE` 记录 `argc`/`a0..an`、`type=SYSCALL` 记录 `exe`/`comm`/`auid`/`ses`，可用于区分 systemd 拉起与交互 shell 启动。
- **ligolo-ng 原生日志与 systemd 时间线**：代理端 stdout/journald 中的 `Agent joined` 对应 agent 会话加入，`Starting tunnel` 对应 `tunnel_start` 启用隧道；`ligolo-proxy.service` 的 journald 可用 `journalctl -u ligolo-proxy.service -o json --no-pager` 导出（字段含 `MESSAGE`、`__REALTIME_TIMESTAMP`、`_SYSTEMD_UNIT`、`SYSLOG_IDENTIFIER`、`_UID`）。systemd 启停（`Starting`/`Started`/`Stopping`/`Stopped`）与 `Restart=on-failure` 触发的 `Scheduled restart job, restart counter is at ...` 给出崩溃/端口冲突时间线。注意本卡辅助工具自产的 `ligoloconf` JSONL 是离线核验记录，**不是** ligolo-ng 原生遥测，两者不要混为同一日志源。日志轮转、清理或改级别会丢失信息行，须与 `ss`、`ip link` 和流量侧交叉验证。
- **TLS 指纹与端口基线**：agent 使用 Go `crypto/tls` 栈时，JA3/JA4 反映的是 Go TLS 参数组合而非 ligolo-ng 专属指纹，与许多 Go 工具共享；`<PROXY_HOST>` 为 IP 字面量时 ClientHello 可能无 SNI（JA4 a 段呈无 SNI 标志）。把「主机罕见 JA3/JA4、无 SNI 或未知 SNI、非标准目的端口 `<PROXY_PORT>`、长连接持续时间与固定重连间隔」组合打分比单看指纹更稳。JA4+ 子字段落点与许可证边界见库内 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)；Suricata 是否输出 `ja4` 字段取决于版本，写规则前查本地输出字段。

ATT&CK 回填（名称与编号仅作出处标注，战术归属以官方页面为准）：

| 编号与名称 | 本卡对应点 | 适用条件与误报/误用边界 |
| --- | --- | --- |
| [T1572 Protocol Tunneling](https://attack.mitre.org/techniques/T1572/)（Command and Control） | agent 主动建连并由代理端 `<IFNAME>` TUN + `route_add <CIDR>` + `tunnel_start` 把靶场网段流量封装进 TLS 隧道传输 | 交接行 R-C2X-106 指定回填；TUN 与隧道技术也广泛用于合法 VPN、远程办公与测试网段互联，须结合进程名、证书、路由范围与会话日志判断 |
| [T1573.002 Encrypted Channel: Asymmetric Cryptography](https://attack.mitre.org/techniques/T1573/002/)（Command and Control） | 代理端用 P-256 测试证书/私钥固定 TLS 服务端身份，agent 经系统信任库或（仅靶场）`-ignore-cert` 完成加密通道 | TLS 本身是正常业务加密，单看「用了 TLS」不构成恶意结论；自签/私有测试 CA 证书、非标端口、持久长连接与 `ligolo-agent` 进程组合才有区分度 |

## 清理与回滚

以下清理只针对本卡自建实验对象；命令中不使用通配删除目录，也不批量 `pkill -f ligolo` 误停同机其他合法进程。

- **停止会话与进程**：先在代理控制台确认无残留会话，再按启动方式停止：systemd 封装执行 `systemctl disable --now ligolo-proxy.service`（`failed` 时追加 `systemctl reset-failed ligolo-proxy.service`），手工启动则用对应终端 `Ctrl+C` 或按 PID 发送 `SIGTERM`；随后停止 `ligolo-agent`（`-retry` 会持续重连，必须先停 agent 再停代理，避免代理端日志刷连接重置）。确认 `ps -eo user,pid,comm,args` 中无本次启动的 `ligolo-proxy`/`ligolo-agent`。
- **撤销 TUN 接口与路由**：代理退出后先 `ip link show <IFNAME>` 与 `ip route` 核对：正常情况下接口随进程退出自动消失；若残留，由 root 执行 `ip link delete <IFNAME>`（会一并移除挂在该接口上的路由）。若手工添加过路由，用与 `route_add` 对称的 `ip route del <CIDR>` 删除；**不执行** `ip route flush` 或清空整机规则，并在删除前备份 `ip route save` 以便按 `ip route restore` 回滚。
- **删除测试证书、私钥与撤销 CA 信任**：按先私钥后公钥的顺序删除本次生成的 `<PROXY_KEY>`、`<PROXY_CERT>`、`test-ca.key`、`test-ca.crt`、`proxy.csr`、`ca.srl`，空目录用 `rmdir` 而非 `rm -rf` 清理，避免误删他人证书。若曾把测试 CA 导入 agent 靶场信任库（如复制进 `/usr/local/share/ca-certificates/` 并执行 `update-ca-certificates`），先删除对应 `.crt` 再按发行版重跑 `update-ca-certificates` 并用信任库查询确认移除。测试 CA 私钥签完即可删除；`rm` 不保证固态硬盘物理扇区擦除，根本原则是测试证书与私钥从不用于靶场外。
- **回滚单元文件与暂存目录**：若安装过 `/etc/systemd/system/ligolo-proxy.service`，部署前已存在同名文件时从 root 私有备份目录用 `cp -a` 还原原文件，原本不存在则确认停止后删除该文件并执行 `systemctl daemon-reload`。删除 `--render` 产生的暂存目录内容（含 `cert-commands.txt`、`ligolo-proxy.service`、`proxy-command.txt`、`agent.env`、`console.txt`、`detection.txt`），确认无残留 `<...>` 渲染文本。
- **清理辅助工具日志与环境变量**：删除本辅助工具生成的 `<LOG_FILE>`（默认 `./cskf.jsonl`）、临时 `cskf.json` 与 `python3 -m py_compile` 产生的 `__pycache__`；在做过注入的 shell 中显式 `unset CSKF_PROXY_HOST CSKF_PROXY_IP CSKF_PROXY_PORT CSKF_API_PORT CSKF_IFNAME CSKF_PROXY_CERT CSKF_PROXY_KEY CSKF_CA_MODE CSKF_ROUTE_CIDR CSKF_LOG_FILE CSKF_LOG_LEVEL CSKF_CONFIG`（逐项列名，不用 `CSKF_*` 通配）。若 `ligolo-proxy`/`ligolo-agent` 二进制仅为本实验放置到 `/usr/local/bin/`，核对哈希确为本次放入的副本后再删除；原机已有同名二进制则保留。
- **回滚后复验清单**：
  - `systemctl is-active ligolo-proxy.service` 返回 `inactive`/`unknown`（已删单元时），`systemctl list-unit-files | grep ligolo-proxy` 无本次自建单元。
  - `ip link show <IFNAME>` 返回非零、`ip route` 无 `<CIDR>` 指向 TUN；`ss -lntup` 无 `<PROXY_PORT>` 与 `<API_PORT>` 监听，`ss -antp` 无到 `<PROXY_PORT>` 的残留连接。
  - `test ! -e <PROXY_KEY>`、`test ! -e <PROXY_CERT>` 返回 0；`stat` 检查备份还原的原文件权限与 SHA-256 与实验前一致。
  - 运行一次纯离线 `python3 ligolo_lab_tool.py --selftest` 仍返回 0（只证明工具正常，不证明系统无残留；系统无残留以上面 systemctl/ip/ss/文件检查为准）。若系统状态无法确定，直接恢复隔离靶场虚拟机快照并核对快照哈希与网络隔离策略。

## 来源与许可

### 库内文件

- 规范与交接：[数据契约](../../../../../项目文档/数据契约.md)（「代码卡」卡头、分段、构建/校验与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与分段注释细则）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-106 需求行；本次按任务限制只写卡文件，未更新认领状态，未改目录 `README.md`）。
- 隧道与证书对照：[frp隧道与系统服务封装](frp隧道与系统服务封装.md)（同目录多文件代码卡排版与离线自检组织参考）、[Chisel封装与认证配置](Chisel封装与认证配置.md)、[自签测试CA与校验](../transport/自签测试CA与校验.md)、[mTLS双向证书通道](../transport/mTLS双向证书通道.md)、[TLS指纹与ALPN_SNI配置](../transport/TLS指纹与ALPN_SNI配置.md)。
- 检测与审计资料：[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Linux 审计日志 README](../../../../Linux/审计日志/README.md)、[日志与内核消息](../../../../Linux/操作命令卡/日志与内核消息.md)。

### 官方文档与上游出处（核对日期 2026-12-23，本卡未重新联网抓取）

| 来源 | 原始地址 | 版本与核对内容 | 许可与适用条件 |
| --- | --- | --- | --- |
| ligolo-ng 官方仓库与 0.9.x 标签 | <https://github.com/nicocha30/ligolo-ng> | ligolo-ng 0.9.x；`ligolo-proxy` 的 `-laddr`/`-api-laddr`/`-certfile`/`-keyfile`/`-tun`/`-nobanner`、`ligolo-agent` 的 `-connect`/`-retry`/`-ignore-cert`/`-selfcert` 与控制台 `session`/`ifcreate`/`route_add`/`tunnel_start` 约定；本库未归档上游源码，精确 flag 与默认端口以目标 0.9.x 二进制 `-h` 输出复核 | GPL-3.0；本卡未复制上游 Go 源码，二进制按发布页 SHA-256 核对后仅用于隔离靶场 |
| OpenSSL 3.x 官方文档与下载页 | <https://www.openssl.org/docs/> ；<https://www.openssl.org/source/> | `req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes`、`-addext subjectAltName`、`x509 -req -copy_extensions copy`、`x509 -noout -ext/-fingerprint`、`verify -purpose`；OpenSSL 3.5 LTS 为当前维护分支 | Apache-2.0（OpenSSL 3.0 起）；仅用于自建测试 CA/证书 |
| Linux 内核 TUN/TAP 文档 | <https://www.kernel.org/doc/Documentation/networking/tuntap.rst> | `/dev/net/tun`、`TUNSETIFF` 创建 TUN 接口需 `CAP_NET_ADMIN`；接口与路由随进程或显式删除回收 | GPL-2.0-or-later（内核文档）；按目标发行版内核版本核对 |
| systemd.exec / systemd.service 手册 | <https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html> ；<https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html> | `AmbientCapabilities=`、`CapabilityBoundingSet=`、`NoNewPrivileges=`、`ProtectSystem=strict`、`ProtectHome=`、`PrivateTmp=`、`Restart=on-failure` 语义 | 手册 XML SPDX 标识为 LGPL-2.1-or-later（据库内来源说明）；指令最低 systemd 版本随条目而异，本卡以 systemd 245+ 为教学基线 |
| Python 3 标准库文档 | <https://docs.python.org/3/library/json.html> ；<https://docs.python.org/3/library/ipaddress.html> | `json.loads(object_pairs_hook=...)` 重复键检测、`ipaddress.IPv4Address`/`IPv4Network` 回环与私网判定 | PSF-2.0；本卡仅用标准库接口 |
| MITRE ATT&CK：T1572、T1573.002 | <https://attack.mitre.org/techniques/T1572/> ；<https://attack.mitre.org/techniques/T1573/002/> | Protocol Tunneling 与 Encrypted Channel: Asymmetric Cryptography 编号与名称对照 | © MITRE，CC BY-SA 4.0；编号与名称仅作出处标注与事实映射 |

### 许可

本卡文字、`certgen.sh`、`ligolo-proxy.service` 模板与 `ligolo_lab_tool.py` 辅助工具均为项目原创补写，采用 MIT 许可；未复制 ligolo-ng 上游 Go 源码，ligolo-ng 二进制与上游仓库按 GPL-3.0 由原发布方授权。systemd 手册机制事实按对应 LGPL-2.1-or-later 文档说明转引，OpenSSL 与 Python 为标准工具/运行时引用，MITRE ATT&CK 编号与名称归 The MITRE Corporation 所有并按 CC BY-SA 4.0 标注。示例中的 `127.0.0.1`、`localhost`、`lab.test`、`11601`/`11602`、`ligolo0`、测试 CN（`cskf-ligolo-lab-ca`）与示意时间戳均为隔离靶场虚构值，不含真实域名、公网 IP、令牌、凭据或密钥。适用条件为 ligolo-ng 0.9.x、Linux 代理端（root 或 `CAP_NET_ADMIN`）、OpenSSL 3.x、Python 3.11+（辅助工具）与 systemd 245+（可选封装），且只在已授权隔离靶场运行。

证据状态：**文档核对**（静态阅读交接行、库内文档与公开命令行约定，未下载或运行 ligolo-ng 0.9.x、未创建 TUN、未采集实机事件与流量）。

取得日期：2026-12-23。
