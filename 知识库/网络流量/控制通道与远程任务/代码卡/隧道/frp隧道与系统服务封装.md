# frp 隧道配置（toml + systemd 单元）（R-C2X-103）
语言/运行时：TOML 1.0（frp 配置）+ systemd unit（INI 风格）+ Python 3.11+ 标准库离线渲染/自检工具（`frp_lab_tool.py`） ｜ 平台与架构：Linux x86_64/aarch64（systemd 245+ 教学基线）；离线自检与 Python 语法检查也可在无 frp 的主机上进行 ｜ 依赖与版本：frp 0.65+（`frps`、`frpc` 官方发行版，Apache-2.0，安装前按发布页 SHA-256 核对二进制）、systemd（`systemd-analyze`、`systemctl`、`journalctl`）、OpenSSL 3.x（仅离线生成/核对测试 CA 与测试证书）、Python 3.11+（仅用标准库 `tomllib` 等） ｜ 前提与权限：仅授权隔离靶场与自有测试服务器；自建测试 CA、服务端与客户端各一份测试证书；部署、创建 `frp` 用户与 systemd 单元需 root；服务以 `User=frp` 非 root 运行；管理端口与代理回环绑定、防火墙限定 ｜ 动作：`frps.toml`（`bindPort`/`proxyBindAddr`/`token`/`tls.force`/证书/回环 `webServer`）与 `frpc.toml`（`serverAddr`/`token`/`loginFailExit = false`/CA/客户端证书/`[[proxies]]` TCP 映射）→ 0600 `EnvironmentFile` 注入 `FRP_TOKEN` 与 frp Go 模板 `{{ .Envs.FRP_TOKEN }}` → `User=frp` 硬化单元与 `frps verify`/`frpc verify` 校验 → 观测 `client login`、`start proxy success`、远程监听、systemd 重启、持久出站与 JA3/JA4 ｜ 占位符：`<FRP_SERVER>`、`<FRP_BIND_PORT>`、`<FRP_TOKEN>`、`<FRPS_CERT>`、`<FRPS_KEY>`、`<CA_PEM>`、`<TUNNEL_NAME>`、`<LOCAL_PORT>`、`<REMOTE_PORT>`、`<FRPC_CERT>`、`<FRPC_KEY>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-103，面向防守方与学习者，说明 frp 0.65+ 反向 TCP 隧道「服务端 `frps` + 客户端 `frpc` + 专用用户 systemd 服务封装」的组成、配置语义、运行条件、校验方法与检测观测面。整卡包含四个配置模板文件 `frps.toml`、`frpc.toml`、`frps.service`、`frpc.service`（各 1 段）以及辅助工具 `frp_lab_tool.py`（11 段）：`frp_lab_tool.py` 只负责 D02 四层配置合并、把非凭据 `<...>` 占位符渲染进模板、按 0600 权限写出 `frps.env`/`frpc.env`、做 TOML/systemd 静态断言并调用官方 `verify`，不自行实现隧道协议，也不替读者启动或修改系统服务。

数据流向：访问者在 frps 主机（或策略允许的位置）连接 `proxyBindAddr` 上的 `<REMOTE_PORT>` → `frps` 通过既有的 `frpc → frps` 控制/代理通道把流量送回 `frpc` → `frpc` 作为客户端连接自己所在主机的 `127.0.0.1:<LOCAL_PORT>`。因此 frpc 侧看到的是一条主动发起的持久出站长连接，被转发服务本身不需要对 frps 开放入站监听。

安全边界：所有示例只使用本机回环地址 `127.0.0.1`、自建测试服务、自建测试 CA 与测试证书及尖括号占位符；不写真实域名、公网 IP、密钥、令牌或外部服务地址。默认配置把控制监听地址 `bindAddr`、代理监听地址 `proxyBindAddr`、管理面 `webServer.addr` 全部收敛到回环，并要求远端映射端口与控制端口均 ≥1024，使 `User=frp` 无需 `CAP_NET_BIND_SERVICE`。本卡聚焦配置语义、隔离部署边界与检测观测，不提供针对真实第三方系统的攻击步骤。frp 线上控制帧与代理数据帧由 frp 自身协议定义，**不套用** D03 信封或 D04 HTTP 接口；D02 只约束本卡辅助工具 `frp_lab_tool.py` 的配置合并、JSON Lines 日志与退出码 0–4。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。库内已有的 frp 0.65.0 配置与日志参考见 [frp与gost.md](../../../../身份权限/凭据获取与身份攻击/命令卡/补充工具/frp与gost.md)；证书与 TLS 对照见 [自签测试CA与校验](../transport/自签测试CA与校验.md)、[mTLS双向证书通道](../transport/mTLS双向证书通道.md)；本卡未改动目录 [README](../README.md) 与交接清单，留由维护者合并导航状态。

证据状态：**文档核对**。字段名、systemd 指令、日志关键字与检测面按交接行、库内文档及已实测过的 `frp与gost.md` 交叉核对；本次**未安装或运行 frp 0.65 二进制、未执行 `systemd-analyze verify`、未启动 systemd 单元、未采集实机日志或抓包**。特别是服务端 `transport.tls.trustedCaFile` 与客户端 `certFile`/`keyFile` 组成的 mTLS 行为，须在目标 frp 0.65+ 发行版上用卡内 `verify` 与握手成败复核，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **frp 原生模板与 `EnvironmentFile` 才是闭环，`"<FRP_TOKEN>"` 不会被 frp 自动替换**。清单中的 `auth.token = "<FRP_TOKEN>"` 表示令牌占位；若把字面量 `<FRP_TOKEN>` 留在 `frps.toml` 里，systemd 注入的环境变量不会被替换进尖括号。本卡 TOML 模板写 `auth.token = "{{ .Envs.FRP_TOKEN }}"`，systemd `EnvironmentFile=/etc/frp/frps.env`（或客户端 `frpc.env`）把 `FRP_TOKEN` 放入进程环境，frp 在加载配置时先执行 Go `text/template` 再解析 TOML。外层辅助工具的四层注入使用 D02 风格的 `CSKF_FRP_TOKEN`（或 `cskf.json` 的 `frp_token`），落盘到 0600 `*.env` 时键名转为不带前缀的 `FRP_TOKEN`；两个名字用途不同，不要混淆。`FRP_TOKEN` 禁止出现在 `ExecStart=`、curl `-u user:pass` 等命令行参数里（`ps`、auditd `EXECVE` 与 systemd 日志都可能记录 argv），也不写入提交入库的 JSON。`EnvironmentFile` 前不加 `-` 前缀：文件缺失时直接启动失败（fail-closed），避免空令牌静默启动。
2. **0600 的读取者是 PID 1，私钥的读取者是 `frp` 用户，两者权限模型不同**。系统级 systemd 由 root 身份的 PID 1 读取 `0600 root:root` 的 `frps.env`/`frpc.env`，在把环境交给子进程后降权到 `User=frp`，所以 `frp` 用户本身不必直接读 env 文件。相反，`transport.tls.keyFile`（`<FRPS_KEY>` 与 `<FRPC_KEY>`）是在服务进程降权后打开的，若设成 `0600 root:root` 会报 `permission denied`；本卡用 `root:frp` 属主组与 `0640`（或 `frp:frp` 的 `0600`）保证 `frp` 可读且他人不可读，绝不设 `0644`。环境变量令牌在同 UID 进程或 root 通过 `/proc` 环境接口可见，因此必须配专用 `frp` 用户（不同业务不要共用同一 UID）和 `NoNewPrivileges=true`，靶场结束即轮换/废弃测试令牌。令牌与管理口令只允许 `[A-Za-z0-9._~-]` 字符集：避免双引号/反斜杠破坏渲染后的 TOML 字符串，也避免 `$`、空格、`#` 被 systemd `EnvironmentFile` 或 shell 误解析；不要用 `source` 执行来历不明的 env 文件（本卡 Python 解析器只按字面量读取）。
3. **只有服务端证书是单向 TLS；mTLS 需要双向各配一对参数**。清单最小行在 `frps` 配 `transport.tls.certFile`/`keyFile`、在 `frpc` 配 `transport.tls.trustedCaFile`：这能让 `frpc` 校验 frps 证书，但 frps 不校验客户端证书，属于**单向服务器认证 TLS**。前提中「服务端与客户端各一份证书」和检测项「mTLS 证书」要靠本卡补齐的三行同时成立：`frps.toml` 的 `transport.tls.trustedCaFile = "<CA_PEM>"`（作为校验客户端证书的 CA 池）以及 `frpc.toml` 的 `transport.tls.certFile = "<FRPC_CERT>"`、`transport.tls.keyFile = "<FRPC_KEY>"`。`transport.tls.force = true` 在服务端表示强制 TLS 接入、在客户端表示强制使用 TLS 连接控制端口，不等于 mTLS。两端证书都必须由 `<CA_PEM>` 对应的测试 CA 直接签发，并分别带 `serverAuth` 与 `clientAuth` 扩展用途；服务端证书 SAN 必须包含 frpc 校验的名称——当 `serverAddr` 为 `127.0.0.1` 时，SAN 须含 `IP:127.0.0.1`（`IP` 类型，不是 `DNS:127.0.0.1`），否则出现 `x509` 主机名不匹配。若只想对照单向 TLS，可在隔离副本中删去上述三行做差分实验，但要同步把预期从「mTLS 双向拒绝」改为「仅客户端校验服务端」。
4. **`proxyBindAddr = "127.0.0.1"`、`bindAddr` 与防火墙是三层不同边界**。`proxyBindAddr` 决定 `[[proxies]].remotePort` 在 frps 主机绑定哪块地址：固定 `127.0.0.1` 时，`ss -lntp` 只看到 `127.0.0.1:<REMOTE_PORT>`，外部网卡发往该端口的包根本到不了 frps 监听套接字，测试访问必须在 frps 本机发起（或对回环套接字做本机抓包）。`frps` 的 `bindAddr` 若不显式设置，上游默认会监听所有网卡（`0.0.0.0`）；本卡 `frps.toml` 显式写 `bindAddr = "<FRP_SERVER>"`，单机示例取 `127.0.0.1` 保持纯回环，双机隔离靶场把 `<FRP_SERVER>` 填为 frps 隔离网卡地址并在 frpc 端保持同一值。防火墙限制 `<FRP_BIND_PORT>` 与 `<REMOTE_PORT>` 是第二道边界（例如只允许靶场客户端地址访问控制端口、丢弃其他来源到这两个端口的流量），用于纵深防御和观察「连接被拒/超时但进程仍在重试」分支；不能拿防火墙规则替代回环绑定，也不能用 `iptables -F` 清空整机规则。
5. **`loginFailExit = false` 改变了失败形态，绕开 systemd `Restart=on-failure`**。`loginFailExit` 默认 `true` 时，frpc 首次登录失败即退出进程，systemd 按 `Restart=on-failure` 在 `RestartSec=5` 后拉起下一次进程；本卡设为 `false` 后，令牌错误、证书拒绝或服务端暂不可达通常表现为 **frpc 进程不退出、留在运行态按 frp 内部退避/重连节奏反复重试登录**，journald 里刷登录/TLS 失败而 `NRestarts` 不增加。`RestartSec=5` 只约束「进程非零退出、被信号杀死或超时」后的 systemd 重启间隔（例如 frps 端口占用直接退出、私钥不可读启动即退出），不是 frpc 内部重试间隔。单元 `[Unit]` 显式写 `StartLimitIntervalSec=60`、`StartLimitBurst=5`，防止真正快速崩溃的进程无限刷重启；触发限流后单元进入 `failed`，恢复前需先修根因再 `systemctl reset-failed`。
6. **`webServer.addr = "127.0.0.1"` 单独出现不会开启管理端口**。frp 管理面板由 `webServer.port` 决定，端口为默认 0（未设置）时不监听。本卡在保留清单要求的 `webServer.addr = "127.0.0.1"` 的同时给出示例 `webServer.port = 17500`，并从 `frps.env` 注入 `webServer.user`/`webServer.password`，使回环管理 API（如 `/api/serverinfo`、`/api/proxy/tcp`）可用于核对客户端数和映射状态。管理面是回环明文 HTTP + Basic Auth：只能在本机 `lo` 接口观察，抓 `lo` 包仍能看到 Basic Auth 头；手工 `curl` 不要用 `-u user:pass` 把口令写进 argv，改用交互输入或本地受限凭据文件。生产与靶场都不得把 `webServer.addr` 改为非回环地址。
7. **TOML 点号键、`[[proxies]]` 作用域与大小写三处易踩坑**。`auth.method`、`transport.tls.certFile`、`webServer.addr` 这类顶层点号键等价于嵌套表键；一旦在前面写过点号键，就不能再用 `[auth]` 或 `[transport.tls]` 重复声明同一表（TOML 会报重复定义表错误）。所有根级点号键必须放在 `[[proxies]]` **之前**——写在 `[[proxies]]` 后面的 `serverPort` 或 `transport.tls...` 会被解析进该代理元素而不是顶层，导致根级缺键或字段放错位置。TOML 键大小写敏感，保持 `webServer`、`proxyBindAddr`、`serverAddr`、`serverPort`、`loginFailExit`、`localIP`、`localPort`、`remotePort`、`trustedCaFile`、`certFile`、`keyFile` 的准确拼写；端口值是不加引号的整数，布尔值是小写 `true`/`false` 不带引号。
8. **systemd 沙箱加固与路径、`log.to`、网络命名空间的相互作用**。`ProtectSystem=strict` 把整个文件系统视图挂成只读（`/dev`、`/proc`、`/sys` 另有 API 文件系统控制），frp 仍能通过 socket 联网，所以**不设 `PrivateNetwork=true`**——否则客户端无法连接外部 frps，且本机命名空间的 `127.0.0.1` 也碰不到宿主机上的回环测试服务。`ProtectHome=true` 隐藏 `/home`、`/root`、`/run/user`，`PrivateTmp=true` 给服务独立 `/tmp`、`/var/tmp`：证书与 CA 若放在这些目录下，宿主机能看到而服务看不到，因此默认证书都放在 `/etc/frp/certs/` 且辅助工具拒绝上述隐藏路径。同理不设置 `log.to` 写文件，保留控制台日志交 journald 收集。`RestrictAddressFamilies` 保留 `AF_UNIX`，以免 journald 原生套接字或本地解析通道受影响；`CapabilityBoundingSet=` 留空丢掉全部 Linux 能力，前提是 `bindPort` 与 `webServer.port` 均 ≥1024。
9. **三种校验各管一层，且 `verify` 需要相同环境变量**。`python3 frp_lab_tool.py --selftest` 只离线读模板、用内存合成令牌展开 `{{ .Envs.* }}` 后用 `tomllib` 解析并断言单元加固项，不建网络连接、不写文件、不需要 root 或 frp 二进制；`--render` 先在内存通过同样断言，再把 6 个文本文件（含 0600 `.env`）写入指定暂存目录。`frps verify -c frps.toml` 与 `frpc verify -c frpc.toml` 检查 frp 0.65 配置 schema 与值约束，必须在**非凭据 `<...>` 已替换后**的文件上执行，并带有与运行时相同的 `FRP_TOKEN` 等环境变量，否则 Go 模板渲染阶段就会失败或令牌为空。`frps verify`/`frpc verify` 不登录远端、不验证两端令牌是否一致，也不测试 `127.0.0.1:<LOCAL_PORT>` 是否有服务监听；`systemd-analyze verify` 只查单元语法/依赖/指令合法性，不展开 Go 模板、不核对两端 token，且在非部署目录运行时若找不到绝对路径 `EnvironmentFile` 或 `ExecStart` 二进制可能给出告警或非零状态。部署后必须用 journald 的登录/代理日志和 `ss` 监听状态做端到端确认。
10. **双机分角色部署，不交叉分发私钥**。`frp_lab_tool.py --render` 把 6 个文件集中到暂存目录是为了统一审查与离线校验，实际部署到两台靶机时只复制该角色需要的子集：frps 主机拿 `frps.toml`、`frps.service`、`frps.env` 与 `frps.crt`/`frps.key`/`ca.crt`；frpc 主机拿 `frpc.toml`、`frpc.service`、`frpc.env` 与 `frpc.crt`/`frpc.key`/`ca.crt`。测试 CA 私钥 `ca.key` 只留在离线签发目录（签完即可删除），**任何一台运行 frps/frpc 的主机都不应持有 CA 私钥**。若在同一台机器用纯回环跑双角色，两组文件名互不冲突（`frps.toml`/`frps.env` 对 `frpc.toml`/`frpc.env`），但仍只监听回环端口。

测试 CA 与服务端/客户端测试证书在离线签发目录用 OpenSSL 3.x 生成（每条命令单行可复制；`-noenc` 对应 OpenSSL 3.x，无口令私钥仅靠文件权限保护）：

| 步骤 | 单行命令（在自建临时签发目录执行） | 预期与权限约束 |
| --- | --- | --- |
| 生成测试根 CA | `openssl req -x509 -newkey rsa:2048 -noenc -sha256 -days 30 -subj "/CN=cskf-frp-lab-ca" -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout ca.key -out ca.crt && chmod 600 ca.key && openssl verify -CAfile ca.crt ca.crt` | `ca.crt` 自签通过；`ca.key` 为 0600 且只留在签发目录 |
| 生成服务端私钥与 CSR | `openssl req -new -newkey rsa:2048 -noenc -sha256 -subj "/CN=cskf-frp-lab-server" -addext "subjectAltName=IP:127.0.0.1,DNS:localhost" -addext "basicConstraints=critical,CA:FALSE" -addext "keyUsage=critical,digitalSignature,keyEncipherment" -addext "extendedKeyUsage=serverAuth" -keyout frps.key -out frps.csr` | CSR 申请 SAN `IP:127.0.0.1` 与 `serverAuth`；`frps.key` 不入库 |
| 签发服务端测试证书 | `openssl x509 -req -in frps.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 30 -sha256 -copy_extensions copy -out frps.crt` | OpenSSL 3.x `-copy_extensions copy` 把 CSR 扩展带入证书；生成临时 `ca.srl` 实验后删除 |
| 生成并签发客户端证书 | `openssl req -new -newkey rsa:2048 -noenc -sha256 -subj "/CN=cskf-frp-lab-client" -addext "basicConstraints=critical,CA:FALSE" -addext "keyUsage=critical,digitalSignature" -addext "extendedKeyUsage=clientAuth" -keyout frpc.key -out frpc.csr && openssl x509 -req -in frpc.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 30 -sha256 -copy_extensions copy -out frpc.crt` | 客户端证书带 `clientAuth`；不与服务端共用同一密钥对 |
| 离线链与用途核对 | `openssl verify -CAfile ca.crt -purpose sslserver frps.crt && openssl verify -CAfile ca.crt -purpose sslclient frpc.crt && openssl x509 -in frps.crt -noout -subject -issuer -serial -fingerprint -sha256 -ext subjectAltName,extendedKeyUsage` | 两次 `verify` 均返回 `OK`；记录测试证书 SHA-256 指纹供与抓包/端点证书对照 |
| 分发到目标目录权限 | 先 `useradd --system --home-dir /nonexistent --no-create-home --shell /usr/sbin/nologin --user-group frp`（已存在 `frp` 用户则跳过），再 `install -d -m 0755 /etc/frp/certs`、`install -m 0644 -o root -g root ca.crt frps.crt /etc/frp/certs/`、`install -m 0640 -o root -g frp frps.key /etc/frp/certs/frps.key`（客户端主机同理换成 `frpc.crt`/`frpc.key`） | 公钥证书与 CA 0644；私钥 `0640 root:frp` 供降权后的 `frp` 用户读取；**不**把 `ca.key` 复制进 `/etc/frp` |

## 配置、占位符与日志

占位符沿用 D02 第 2 节与 R-C2X-103 清单行，只列本卡用到的项：D02 固定表内为 `<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>`；清单行特有的 8 个占位符（`<LOCAL_PORT>` 已在 D02）与 mTLS 客户端证书路径 `<FRPC_CERT>`/`<FRPC_KEY>` 属于卡内声明（跨卡复用前应由维护者登记 D02/D18，本卡按约定不改公共表）。Python 工具没有编译器宏，四层优先级为「命令行 > `CSKF_*` 环境变量 > JSON 字段（`--config` > `CSKF_CONFIG` > `./cskf.json`）> 模块常量 `DEFAULTS`（相当于编译期宏层）」；空字符串 `CSKF_*` 视为未设置，`frp_token`/`frp_dash_password` 在 JSON 中留空同样视为未提供。

| 占位符 | 来源、类型与默认值 | JSON 字段 | 外层环境变量（D02 注入） | 命令行 / Python 常量层 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<FRP_SERVER>` | 清单行，string/IP，默认 `127.0.0.1` | `frp_server` | `CSKF_FRP_SERVER` | `--frp-server` / `DEFAULTS["frp_server"]` | 同时写入 frps `bindAddr` 与 frpc `serverAddr`；只接受回环或 RFC1918 私网 IPv4 字面量，示例仅用 `127.0.0.1`，拒绝 `0.0.0.0` 与公网地址 |
| `<FRP_BIND_PORT>` | 清单行，uint16，默认 `17000` | `frp_bind_port` | `CSKF_FRP_BIND_PORT` | `--frp-bind-port` / `17000` | frps `bindPort` 与 frpc `serverPort` 共用同一值；范围 1024–65535（非特权用户可绑），不得与 `<REMOTE_PORT>` 相同 |
| `<FRP_TOKEN>` | 清单行，secret，无默认（必填于实际渲染） | `frp_token`（示例留空） | `CSKF_FRP_TOKEN`（禁止命令行） | 不设 CLI 参数；`DEFAULTS` 恒空串 | 渲染写入 `frps.env`/`frpc.env` 的 `FRP_TOKEN`（0600）；frp 通过 `{{ .Envs.FRP_TOKEN }}` 读取；16–256 字符，仅 `[A-Za-z0-9._~-]` |
| `<FRPS_CERT>` | 清单行，path，默认 `/etc/frp/certs/frps.crt` | `frps_cert` | `CSKF_FRPS_CERT` | `--frps-cert` / 默认路径 | frps 服务端证书 PEM（测试 CA 签发，SAN 含连接 IP）；宿主文件 0644；不得位于 `ProtectHome`/`PrivateTmp` 隐藏的目录 |
| `<FRPS_KEY>` | 清单行，path，默认 `/etc/frp/certs/frps.key` | `frps_key` | `CSKF_FRPS_KEY` | `--frps-key` / 默认路径 | frps 私钥 PEM；目标权限 `0640 root:frp`（降权后读取）；不读入日志、不入库 |
| `<CA_PEM>` | 清单行，path，默认 `/etc/frp/certs/ca.crt` | `ca_pem` | `CSKF_CA_PEM` | `--ca-pem` / 默认路径 | 测试 CA 公钥证书 PEM；客户端作 `trustedCaFile`、服务端作客户端证书信任池；对应 D02 `<TLS_CA>` 角色 |
| `<TUNNEL_NAME>` | 清单行，string，默认 `cskf-lab-tcp` | `tunnel_name` | `CSKF_TUNNEL_NAME` | `--tunnel-name` / 默认值 | `[[proxies]].name`，1–64 字符，仅 `[A-Za-z0-9_-]`；frps/frpc 日志与映射记录中的代理名 |
| `<LOCAL_PORT>` | D02 2.6，uint16，默认 `8080` | `local_port` | `CSKF_LOCAL_PORT` | `--local-port` / `8080` | frpc 侧回环目标端口 `localPort`（`localIP` 固定 `127.0.0.1`）；1–65535，frpc 只主动连接故可指向低端口测试服务 |
| `<REMOTE_PORT>` | 清单行，uint16，默认 `18080` | `remote_port` | `CSKF_REMOTE_PORT` | `--remote-port` / `18080` | frps 侧映射监听端口 `remotePort`；1024–65535，默认受 `proxyBindAddr="127.0.0.1"` 与防火墙双重约束 |
| `<FRPC_CERT>`（补充 mTLS） | 卡内补充，path，默认 `/etc/frp/certs/frpc.crt` | `frpc_cert` | `CSKF_FRPC_CERT` | `--frpc-cert` / 默认路径 | frpc 客户端证书 PEM（`clientAuth`），对应清单「客户端各一份证书」与 mTLS 观测；对应 D02 `<TLS_CERT>` 角色 |
| `<FRPC_KEY>`（补充 mTLS） | 卡内补充，path，默认 `/etc/frp/certs/frpc.key` | `frpc_key` | `CSKF_FRPC_KEY` | `--frpc-key` / 默认路径 | frpc 客户端私钥 PEM，目标权限 `0640 root:frp`；对应 D02 `<TLS_KEY>` 角色，不打印不入库 |
| `<CONFIG_FILE>` | D02 2.4，path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` / `DEFAULTS` 外层入口常量 | 可选 JSON 覆盖文件；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键；显式指定但不存在退出 1（`E_ARG`） |
| `<LOG_FILE>` | D02 2.4，path，默认 `./cskf.jsonl` | `log_file` | `CSKF_LOG_FILE` | `--log-file` / `./cskf.jsonl` | 仅辅助工具写 D02 JSONL 日志（`0600` 追加）；`--selftest` 强制写 `stderr` 不落盘；`-` 表示 `stderr`；不是 frp 自身日志路径 |
| `<LOG_LEVEL>` | D02 2.4，enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` / `INFO` | 辅助工具日志过滤级别 `DEBUG`/`INFO`/`WARN`/`ERROR`；与 TOML 中固定 `log.level = "info"`（frp 自身日志）相互独立 |

辅助工具的其余固定值（不另设 `<...>` 占位符）：`webServer.port = 17500` 写在 `frps.toml` 模板内可直接改；管理用户名由 JSON `frp_dash_user`/`CSKF_FRP_DASH_USER`/`--frp-dash-user` 注入（默认 `cskf-viewer`），管理口令由 `frp_dash_password`/`CSKF_FRP_DASH_PASSWORD` 注入（**不设命令行参数**，16–128 位 `[A-Za-z0-9._~-]`），落盘到 `frps.env` 的 `FRP_DASH_USER`/`FRP_DASH_PASSWORD`。`webServer.port` 保持 ≥1024（本卡固定 17500），故 `frp` 用户无需任何绑定低端口能力。

隔离靶场 `cskf.json` 示例（合法 JSON，无注释与尾随逗号；只含本卡字段，两个凭据字段留空表示运行时经 `CSKF_FRP_TOKEN`/`CSKF_FRP_DASH_PASSWORD` 注入；默认全部回环地址）：

```json
{
  "frp_server": "127.0.0.1",
  "frp_bind_port": 17000,
  "frp_token": "",
  "frps_cert": "/etc/frp/certs/frps.crt",
  "frps_key": "/etc/frp/certs/frps.key",
  "frpc_cert": "/etc/frp/certs/frpc.crt",
  "frpc_key": "/etc/frp/certs/frpc.key",
  "ca_pem": "/etc/frp/certs/ca.crt",
  "tunnel_name": "cskf-lab-tcp",
  "local_port": 8080,
  "remote_port": 18080,
  "frp_dash_user": "cskf-viewer",
  "frp_dash_password": "",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；`frp_token` 与 `frp_dash_password` 留空时直接 `--render` 会拒绝并退出 1（`--selftest` 例外，改用内存合成测试值）；填入测试凭据的临时 `cskf.json` 不得提交入库，用后即删。
检测/噪声：读取 JSON 只产生本机文件读访问；`config.loaded` 日志只记合并后的非敏感地址、端口与模式，不打印 JSON 原文、证书路径列表或任何令牌/口令值。

辅助工具按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM、每行一个对象 ≤4 KiB、不美化）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `frpconf`）、`event`、`session_id`（本卡无会话标识恒为 `""`）、`task_id`（恒为 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符，去换行并脱敏），可选 `err`、`remote_addr`、`bytes`、`duration_ms`，不新增扩展字段。事件名：`config.loaded`、`config.unknown_fields`、`selftest.ok`、`render.done`、`verify.exec`、`verify.ok`、`fatal`。下列为**虚构示意输出**（时间戳非实测），frps/frpc 自身日志则是 journald 中的文本行而非该 JSONL：

```jsonl
{"ts":"2026-12-23T08:00:00.101Z","level":"INFO","component":"frpconf","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"lab configuration validated","remote_addr":"127.0.0.1:17000"}
{"ts":"2026-12-23T08:00:00.118Z","level":"INFO","component":"frpconf","event":"render.done","session_id":"","task_id":"","rc":0,"msg":"staging files rendered; secrets kept in 0600 env files","bytes":5210}
{"ts":"2026-12-23T08:00:01.050Z","level":"INFO","component":"frpconf","event":"selftest.ok","session_id":"","task_id":"","rc":0,"msg":"offline template and unit checks passed","bytes":4800}
{"ts":"2026-12-23T08:00:02.210Z","level":"INFO","component":"frpconf","event":"verify.ok","session_id":"","task_id":"","rc":0,"msg":"frps/frpc verify and systemd-analyze verify passed","bytes":3,"duration_ms":142}
{"ts":"2026-12-23T08:00:03.330Z","level":"ERROR","component":"frpconf","event":"fatal","session_id":"","task_id":"","rc":3,"msg":"lab tool aborted","err":"E_VERIFY: frps verify failed (exit status 1): config validation failed; token=***"}
```
条件：仅在隔离靶场运行辅助工具时查看；日志文件权限收紧为 0600，用完删除且不提交；每行可用 `jq -c .` 校验，`rc` 只取 0–4，`bytes` 在 `verify.ok` 中表示通过的检查项数而非网络流量字节数。
检测/噪声：这是辅助工具的自有记录，不是 systemd、内核或 frp 原生遥测，不能单独作为「隧道已建立」的证据；frp 原生日志与 `clientCounts`、监听套接字、进程外联需另行核对（见收尾「对应检测观测」），日志中绝不出现 `<FRP_TOKEN>`、管理口令或私钥内容。

| 退出码 | 短码 | 触发场景（`frp_lab_tool.py` 返回值） | 与第三方命令/运行态的区别 |
| --- | --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部离线断言通过；`--render` 成功写出暂存文件；`--verify-dir` 官方 verify 全部通过 | `frps verify`、`frpc verify` 自身成功也返回 0；systemd 服务运行期是否登录成功不由 `verify` 退出码表示 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知/重复冲突参数（自定义解析器错误固定归 1，不用 argparse 默认 2）；模式未三选一；端口越界或绑定/远端端口相同、非回环非私网主机或 `0.0.0.0`、凭据为空或字符集不符、路径落在隐藏目录；显式 `--config` 不存在；`--render` 缺 `--out-dir` 或指向系统根目录；verify 所需二进制不存在 | `frps`/`frpc` 自身配置错误通常退出 1（原生退出码不是 D02 分类），systemd 记录原始 `status=...`，由 `Restart=on-failure` 处理 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 子进程调用超过 20 秒护栏（`E_TIMEOUT`）；非权限类文件 I/O 或未预期异常（`E_INTERNAL`）；子进程无法启动的其他 OS 错误 | frpc 运行期网络断开/连接超时在 `loginFailExit=false` 下**不退出进程**，辅助工具已结束故无退出码，应看 frpc journal 与重连日志 |
| 3 | `E_JSON` / `E_VERIFY` | JSON BOM、非 UTF-8、语法错、重复键、顶层非对象、超 1 MiB（`E_JSON`）；字段类型不符、整数解析失败、env 重复键/格式错、`*.env` 权限非 0600、模板残留 `<...>`、Go 模板展开后 TOML 解析失败、跨端字段或单元加固断言失败（`E_VERIFY`）；`frps verify`/`frpc verify`/`systemd-analyze verify` 非零退出 | 权限拒绝读文件优先归 4（见下）；`systemd-analyze verify` 在暂存路径找不到 `/etc/frp/*.env` 导致的告警需按目标环境先部署核对 |
| 4 | `E_PERM` | JSON、模板或 env 文件读取被拒（`PermissionError`）；子进程报 `permission denied`；写暂存目录权限不足 | 运行期 `frp` 用户读私钥被拒对应 systemd 单元启动失败；令牌鉴权被拒在 frps/frpc 日志观察，可归 `E_AUTH`（4）语义做检测映射，辅助工具本身不登录服务器 |

构建：`python3 -m py_compile frp_lab_tool.py`（Python 3.11+ 标准库，仅做语法编译检查，产生的 `__pycache__` 不提交；四个 TOML/unit 文件为文本模板无需编译，经 `python3 frp_lab_tool.py --render --template-dir . --out-dir <本地暂存目录>` 替换非凭据 `<...>` 后使用；frp 0.65+ 官方发行版 `frps`/`frpc` 按发布页 SHA-256 核对后放到 `/usr/local/bin/`，二进制不入库）。

校验：`python3 frp_lab_tool.py --selftest --template-dir .`（离线内存自检，无网络无落盘，期望 stdout 出现 `selftest ok:` 且退出码 0）；随后在已渲染目录执行 `frps verify -c frps.toml` 与 `frpc verify -c frpc.toml`（frp 0.65+；也可运行 `python3 frp_lab_tool.py --verify-dir <本地暂存目录>`，由工具从 0600 `*.env` 读取环境注入子进程并依次执行 `frps verify -c ...`、`frpc verify -c ...` 与 `systemd-analyze verify`，期望退出码 0 且输出 `verify ok`）。

## 代码单元

四个配置模板各为完整单文件；`frp_lab_tool.py` 按职责分为 11 段（下方小节 5–15）。各文件按所属文件名与段序拼合（去掉各块首行段标注注释）即得完整的 `frps.toml`、`frpc.toml`、`frps.service`、`frpc.service` 与 `frp_lab_tool.py`。TOML/unit 模板注释中的占位符仅作说明，辅助工具检查未替换占位符时会忽略注释行。

### 1. `frps.toml`：服务端控制端口、强制 TLS/mTLS、回环代理与管理面

本段给出 `frps.toml` 完整模板，保存后作为 `--template-dir` 下的输入文件。非凭据参数用 `<...>` 占位，令牌与管理凭据保留 `{{ .Envs.* }}` 交给 frp 原生模板在运行时从 EnvironmentFile 环境展开；`trustedCaFile` 与第 2 段客户端证书配套构成 mTLS。保存时须保持全部点号键位于文件根部（本模板不含 `[[proxies]]`，不存在代理表截断问题）。

```toml
# frps.toml 第 1/1 段：frp 服务端配置模板（frp 0.65+，仅授权隔离靶场）
# 用途：接受 frpc 控制连接并承载 TCP 代理映射；不提交真实令牌、私钥或主机地址。
# 渲染规则：由 frp_lab_tool.py 替换尖括号占位符；双花括号 Envs 由 frp 原生模板展开。
# 环境来源：systemd EnvironmentFile=/etc/frp/frps.env（0600 root:root）提供三个环境变量。
# 手工 verify 前必须保证 FRP_TOKEN、FRP_DASH_USER、FRP_DASH_PASSWORD 已注入当前环境，
# 或直接用 frp_lab_tool.py --verify-dir 由工具读取 env 文件后传给子进程。
# 权限前提：frps.key 必须让运行单元中的 frp 用户可读（建议 0640 root:frp）。

# 控制监听：bindAddr 与 frpc 的 serverAddr 取同一值，单机示例固定回环。
# 显式写出 bindAddr 可避免上游默认监听 0.0.0.0 导致所有网卡暴露控制端口。
bindAddr = "<FRP_SERVER>"
# bindPort 对应清单 FRP_BIND_PORT，建议 1024-65535 且与代理 remotePort 不同。
bindPort = <FRP_BIND_PORT>

# 代理监听边界：所有 remotePort 只绑定 frps 本机回环，外部主机不能直接连接。
# 若需从另一台隔离测试机访问 remotePort，须显式评估改地址并加防火墙源限制；
# 本卡默认保持回环，远端端口另有防火墙规则做纵深防御。
proxyBindAddr = "127.0.0.1"

# 认证配置：token 方法；两端 auth.token 必须逐字节相同。
# 不在磁盘 TOML 写明文令牌，由环境变量经 Go 模板渲染为字符串。
auth.method = "token"
auth.token = "{{ .Envs.FRP_TOKEN }}"

# 传输 TLS：force=true 强制控制连接走 TLS，拒绝明文接入。
# certFile/keyFile 为测试 CA 签发的服务端证书与私钥，SAN 覆盖连接所用地址。
transport.tls.force = true
transport.tls.certFile = "<FRPS_CERT>"
transport.tls.keyFile = "<FRPS_KEY>"
# mTLS 服务端一侧：信任同一测试 CA 并要求校验客户端证书。
# 仅配 certFile/keyFile 而删掉本行则退化为单向 TLS（见正文易错点第 3 条）。
transport.tls.trustedCaFile = "<CA_PEM>"

# 管理面板（dashboard）：只绑回环；port 为 0 会禁用监听，这里给示例端口 17500。
# 凭据同样来自环境变量，避免写入可提交的 TOML。
webServer.addr = "127.0.0.1"
webServer.port = 17500
webServer.user = "{{ .Envs.FRP_DASH_USER }}"
webServer.password = "{{ .Envs.FRP_DASH_PASSWORD }}"

# 日志级别保持 info 才能看到 client login、start proxy success 等信息行。
# 不写 log.to 文件路径：默认输出到 stdout/stderr，由 journald 收集。
# 这样与 systemd 单元 ProtectSystem=strict 的只读根视图兼容。
log.level = "info"
# 关闭 ANSI 颜色转义序列，避免 journald MESSAGE 中出现控制字符影响关键字检索。
log.disableLogColor = true
```
条件：见卡头前提；本段另需 frp 0.65+ `frps`，`<FRPS_CERT>`/`<FRPS_KEY>` 与 `<CA_PEM>` 指向已存在且权限正确的测试证书文件；所有占位符由 `frp_lab_tool.py` 渲染后，并通过 `frps verify` 与 `frp` 用户可读性核对。
检测/噪声：静态配置文件本身不产生流量；其内容（`proxyBindAddr`、`webServer.addr`、`bindPort`）决定后续 `ss -lnt` 监听面；文件写入/改名在 auditd 路径 watch 与文件完整性监控中可见，TOML 内不含令牌明文。

### 2. `frpc.toml`：客户端登录重试、CA 与客户端证书、TCP 反向映射

本段给出 `frpc.toml` 完整模板：`loginFailExit = false` 让登录失败留在进程内重试，`[[proxies]]` 放在所有根级点号键之后以固定 TOML 归属关系。`localIP` 固定 `127.0.0.1` 表示只转发到 frpc 所在主机的本地回环服务；`<FRPC_CERT>`/`<FRPC_KEY>` 对应第 1 段服务端 `trustedCaFile` 完成 mTLS 客户端侧认证。

```toml
# frpc.toml 第 1/1 段：frp 客户端配置模板（frp 0.65+，仅授权隔离靶场）
# 用途：主动向 frps 控制端口发起持久出站连接，把远端端口流量转回本机回环服务。
# 渲染规则：frp_lab_tool.py 先替换尖括号占位符，frp 再展开双花括号 Envs 模板。
# 环境来源：systemd EnvironmentFile=/etc/frp/frpc.env（0600 root:root）提供 FRP_TOKEN。
# 手工执行 frpc verify 前须先 export FRP_TOKEN（或加载同一 env），否则模板渲染失败。
# 私钥读取者是降权后的 frp 用户，frpc.key 权限应为 0640 root:frp 而非 0600 root:root。

# 服务端地址与端口：与 frps.toml 的 bindAddr/bindPort 对应，示例均为回环值。
# serverAddr 用 IP 字面量时 Go TLS 默认按该 IP 校验服务端证书 SAN，不发域名 SNI。
serverAddr = "<FRP_SERVER>"
# serverPort 必须与 frps bindPort 相等，范围为 1024-65535。
serverPort = <FRP_BIND_PORT>

# token 认证：与 frps 端由同名环境变量注入，避免两份令牌写进磁盘配置。
# 渲染后运行时令牌只存于内存与进程环境，不写进 ExecStart 命令行。
auth.method = "token"
auth.token = "{{ .Envs.FRP_TOKEN }}"

# 登录失败不退出：token 错误或 frps 暂不可达时 frpc 保持运行并重试。
# 因此 systemd 的 RestartSec=5 不会参与这类失败，观测重点是应用重试日志而非进程重启。
loginFailExit = false

# 传输强制 TLS；trustedCaFile 用于校验 frps 服务端证书链与 SAN（不关闭校验）。
# 不设置任何 insecure/跳过校验开关；自签私有 CA 必须通过 trustedCaFile 信任。
transport.tls.force = true
transport.tls.trustedCaFile = "<CA_PEM>"

# mTLS 客户端一侧：向服务端提交测试 CA 签发的客户端证书与私钥。
# 若只保留 trustedCaFile 而删去下面两行，则只是客户端校验服务端的单向 TLS。
transport.tls.certFile = "<FRPC_CERT>"
transport.tls.keyFile = "<FRPC_KEY>"

# 日志输出到控制台由 journald 接管，保持 info 级别以记录 login 与代理启动结果。
log.level = "info"
log.disableLogColor = true

# 注意：TOML 的 [[proxies]] 开启数组元素表，之后所有未显式限定表的键都属于该元素。
# 因此 serverPort、auth、transport.tls 等根级键一律写在上面，不得移到本段之后。
[[proxies]]
# name 在同一 frps 登录会话内唯一；冲突时服务端拒绝新建同名代理并记日志。
name = "<TUNNEL_NAME>"
# type=tcp 表示四层 TCP 端口转发，不解析 HTTP 七层协议，也不改写应用数据。
type = "tcp"
# localIP 固定回环：只允许触达 frpc 本机回环上的自建测试服务。
localIP = "127.0.0.1"
# localPort 是 frpc 主机上被转发服务监听的端口，frpc 以客户端身份连接它。
localPort = <LOCAL_PORT>
# remotePort 是 frps 上开启监听的端口，受 proxyBindAddr 回环绑定约束。
remotePort = <REMOTE_PORT>
```
条件：见卡头前提；本段另需 `<LOCAL_PORT>` 对应的自建测试服务已在 frpc 所在网络命名空间的 `127.0.0.1` 监听（未监听时控制通道仍可登录，但访问远端端口会在本地回源时失败），`<FRP_BIND_PORT>` 与 `<REMOTE_PORT>` 不冲突。
检测/噪声：运行后产生 `frpc` 进程到 `<FRP_SERVER>:<FRP_BIND_PORT>` 的持久出站 TCP 连接；成功登录并注册后出现 `login to server success`、`proxy added: [<TUNNEL_NAME>]`、`start proxy success` 类文本日志；失败重试产生周期性出站重连与失败日志，无进程退出码。

### 3. `frps.service`：服务端专用用户、0600 环境与只读硬化单元

本段给出 `frps.service` 完整单元模板，逐字满足清单要求的 `User=frp`、`ExecStart`、`Restart`、`RestartSec`、`NoNewPrivileges=true` 与 `ProtectSystem=strict`。`EnvironmentFile` 由 PID 1 读取，服务进程本身不写业务文件；`ProtectHome` 与 `PrivateTmp` 配合第 1 段证书位于 `/etc/frp/certs` 的前提。部署到 `/etc/systemd/system/frps.service` 前若同名单元已存在，必须先备份并核对不是既有业务服务。

```ini
# frps.service 第 1/1 段：frp 服务端 systemd 单元（保存为 /etc/systemd/system/frps.service）
# 仅用于隔离靶场；安装前备份同名既有单元，禁止直接覆盖他人 frps 服务。
[Unit]
# 说明文字不含凭据，systemctl status 与 journald 启动行会展示该描述。
Description=frp server (isolated lab, R-C2X-103)
# 网络联机后再启动；frps 主要做本地 bind，此依赖为跨机或双栈场景留出确定性顺序。
After=network-online.target
Wants=network-online.target
# 60 秒内最多启动爆发 5 次，超过则进入 failed，避免崩溃循环占满日志与 CPU。
StartLimitIntervalSec=60
StartLimitBurst=5

[Service]
# simple 类型：ExecStart 主进程一 exec 即视为启动，真正可用性须看 frps 自身日志与端口。
Type=simple
# 专用非 root 用户与同名组；不共用业务账号，降低 /proc 环境变量跨服务可读风险。
User=frp
Group=frp
# 必需环境文件（无 - 前缀）：由 root PID 1 读取，权限 0600 root:root，缺失即拒绝启动。
# 文件内只写 KEY=VALUE（FRP_TOKEN、FRP_DASH_USER、FRP_DASH_PASSWORD），不写 export。
EnvironmentFile=/etc/frp/frps.env
# 固定 ExecStart：令牌不经 argv 传递；配置绝对路径与部署位置一致。
ExecStart=/usr/local/bin/frps -c /etc/frp/frps.toml

# 仅非零退出、信号终止或超时触发重启；systemctl stop 的正常停止不重启。
Restart=on-failure
# 进程退出后等待 5 秒再拉起；不影响 loginFailExit 相关的 frpc 进程内重试节奏。
RestartSec=5
# 收到停止信号后 15 秒仍未退出则由 systemd 强杀主进程并回收控制组。
TimeoutStopSec=15
# 新建文件默认权限掩码：任何意外生成的文件默认仅 owner 可读写。
UMask=0077

# 禁止通过 setuid/file capability 等机制再提权。
NoNewPrivileges=true
# 严格只读根视图：服务仍能 bind/connect 网络，但不能改写 /etc、/usr 或写日志文件。
ProtectSystem=strict
# 隐藏 /home、/root 与 /run/user：证书必须放在 /etc/frp/certs 而非家目录。
ProtectHome=true
# 独立私有临时目录：服务看不到宿主 /tmp 下的证书或暂存文件。
PrivateTmp=true
# 私有最小 /dev 视图，仅保留 null/zero/random 等基础字符设备。
PrivateDevices=true
# 禁止修改内核 tunables、加载/卸载模块、改动 cgroup 配置。
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
# 清空能力边界集合：绑定端口均 >=1024，无需 CAP_NET_BIND_SERVICE。
CapabilityBoundingSet=
# 仅允许 IPv4、IPv6 与本地 AF_UNIX（journald/本地解析通道），禁止其他协议族。
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
# 锁定进程 personality 并禁用时钟修改以外的实时调度与 SUID 路径（不支持的内核指令按 systemd-analyze 核对）。
LockPersonality=true
RestrictRealtime=true
RestrictSUIDSGID=true
SystemCallArchitectures=native
# 提高单进程句柄上限以承载并发 TCP 映射连接。
LimitNOFILE=65535
# stdout/stderr 统一进 journald，并以 frps 作为 SYSLOG_IDENTIFIER 便于规则筛选。
StandardOutput=journal
StandardError=journal
SyslogIdentifier=frps

[Install]
# enable 后在 multi-user.target.wants 下创建指向本单元的符号链接，开机自动拉起。
WantedBy=multi-user.target
```
条件：见卡头前提；本段另需 `frp` 用户与组已创建、以 `frp` 用户身份 `id` 可解析，frps 二进制位于 `/usr/local/bin/frps`，`/etc/frp/frps.env` 为 0600，`bindPort`/`webServer.port`/`remotePort` 均 ≥1024 且未被占用；部署单元改动后执行 `systemctl daemon-reload`。
检测/噪声：单元文件写入与 `.wants/` 符号链接创建属持久化/配置面观测（auditd `-w /etc/systemd/system -p wa`）；启停产生 journald `Starting`/`Started`/`Stopping` 与重启计数日志；进程以非 root UID 运行，可用 `ps -o user,comm,args` 核对 `User=frp` 生效。

### 4. `frpc.service`：客户端专用用户、回环转发与重连硬化单元

本段给出 `frpc.service` 完整单元模板，与 frps 单元保持同一安全基线，但 `EnvironmentFile` 指向只含 `FRP_TOKEN` 的 `frpc.env`，`ExecStart` 调用 `frpc`。单元故意不写 `PrivateNetwork=true`，否则客户端既连不上 frps，也碰不到宿主网络命名空间中的 `127.0.0.1:<LOCAL_PORT>`。若 frpc 与 frps 分处两台机器，本单元只部署在 frpc 主机，不与远端服务建立 systemd 依赖。

```ini
# frpc.service 第 1/1 段：frp 客户端 systemd 单元（保存为 /etc/systemd/system/frpc.service）
# 仅用于隔离靶场；客户端与服务端分机部署时，本文件只出现在 frpc 主机。
[Unit]
# 描述明确标注实验用途，便于审计人员区分自建测试单元与业务隧道。
Description=frp client (isolated lab, R-C2X-103)
# 出站连接需要网络可用；若与 frps 同机回环测试，登录重试由 loginFailExit=false 兜底。
After=network-online.target
Wants=network-online.target
# 限制真实崩溃重启频率；token/TLS 拒绝因 loginFailExit=false 通常不触发此限流。
StartLimitIntervalSec=60
StartLimitBurst=5

[Service]
# 主进程直接以前台模式运行，由 systemd 跟踪单一主 PID 与整个控制组。
Type=simple
# 降权到专用 frp 用户/组；该用户只负责出站连接与读取自己的配置/证书。
User=frp
Group=frp
# 客户端环境文件仅含 FRP_TOKEN，0600 root:root，由 PID 1 在降权前读入。
EnvironmentFile=/etc/frp/frpc.env
# 固定客户端配置路径；命令行不含令牌、服务器地址或证书参数。
ExecStart=/usr/local/bin/frpc -c /etc/frp/frpc.toml

# 进程异常退出才重启；loginFailExit=false 时登录失败不退出，故保持 active 并内部重试。
Restart=on-failure
# systemd 层面的重启间隔固定 5 秒，与应用内部重连间隔分开判读。
RestartSec=5
# 正常 stop 在 15 秒内完成；超时后 systemd 清理整个控制组，避免遗留孤儿转发连接。
TimeoutStopSec=15
UMask=0077

# 禁提权与严格只读文件系统：frpc 无需向 /etc 或 /usr 写入任何运行时状态。
NoNewPrivileges=true
ProtectSystem=strict
# 证书须位于 /etc/frp/certs；放在 /root 或家目录会被 ProtectHome 隐藏。
ProtectHome=true
# 私有 /tmp 与 /var/tmp 互不影响宿主文件，避免在临时目录交换证书/配置。
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
# 客户端只做出站 connect（本地端口也 >=1024 或由外部监听），不需要任何 Linux 能力。
CapabilityBoundingSet=
# 保留 AF_UNIX 供本地日志/解析使用；不加 PrivateNetwork 以保留出站与回环可达性。
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
LockPersonality=true
RestrictRealtime=true
RestrictSUIDSGID=true
SystemCallArchitectures=native
# TCP 转发并发连接会占用大量套接字句柄，保留足够的 fd 上限。
LimitNOFILE=65535
# 输出交给 journald；过滤条件可用 _SYSTEMD_UNIT=frpc.service 或 SYSLOG_IDENTIFIER=frpc。
StandardOutput=journal
StandardError=journal
SyslogIdentifier=frpc

[Install]
# 开机目标挂载点；清理时 disable 会删除 multi-user.target.wants 下对应链接。
WantedBy=multi-user.target
```
条件：见卡头前提；本段另需 `/usr/local/bin/frpc`、`/etc/frp/frpc.toml`、`/etc/frp/frpc.env` 与 frpc 证书就位，`<FRP_SERVER>:<FRP_BIND_PORT>` 在靶场网络可达（回环模式要求与 frps 同网络命名空间）。
检测/噪声：启动后 frpc 由 `User=frp` 身份发起出站到 `<FRP_BIND_PORT>` 的长连接；正常停止产生 systemd `Stopping`/`Stopped` 日志与连接关闭（TCP FIN/RST）；异常退出或重启出现 `Scheduled restart`/`restart counter` 类记录，而登录失败重试只表现为应用日志与出站 SYN/连接变化。

### 5. `frp_lab_tool.py` 第 1/11 段：导入、常量、默认值与受控错误

本段声明辅助工具 `frp_lab_tool.py` 的文件头、标准库导入、D02 常量与正则、`DEFAULTS` 默认配置、环境变量和命令行映射，以及统一携带 D02 退出码和短码的 `CardError`。凭据字段 `frp_token`、`frp_dash_password` 不进入 `CLI_FLAGS`，确保它们永远不会作为命令行参数传入。

```python
# frp_lab_tool.py 第 1/11 段：导入、常量、默认值与受控错误
# 用途：为 frp 隧道配置模板提供 D02 四层注入、离线自检、0600 env 生成与官方 verify 封装。
# 运行：Python 3.11+（需标准库 tomllib），仅标准库依赖；由用户显式用 python3 调用。
# 边界：不自行实现隧道协议，不启动或修改 systemd 单元，不打开网络套接字；--render 只写指定暂存目录。
import argparse
import ipaddress
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# MAX_CFG_BYTES 为 D02 配置文件 1 MiB 上限；模板单文件限制为 256 KiB 防异常大输入。
MAX_CFG_BYTES = 1048576
MAX_TEMPLATE_BYTES = 262144
# LOG_LEVELS 把 D02 日志级别名映射为阈值整数，数字越小越详细。
LOG_LEVELS = {'DEBUG': 0, 'INFO': 1, 'WARN': 2, 'ERROR': 3}
# RFC1918_NETS 限定隔离靶场私网 IPv4 范围，公网地址与 0.0.0.0 一律拒绝。
RFC1918_NETS = tuple(ipaddress.ip_network(n) for n in (
    '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
# 四个需要渲染非凭据占位符的模板文件名；文件名固定，避免任意路径覆盖。
TEMPLATE_FILES = ('frps.toml', 'frpc.toml', 'frps.service', 'frpc.service')
# TOKEN_RE 同时约束 frp 令牌字符集，保证 env 行与渲染后 TOML 双引号字符串都安全。
TOKEN_RE = re.compile(r'^[A-Za-z0-9._~-]{16,256}$')
# DASH_PASS_RE 限定管理口令长度 16-128 且只用无 shell/TOML 转义歧义字符。
DASH_PASS_RE = re.compile(r'^[A-Za-z0-9._~-]{16,128}$')
# DASH_USER_RE、NAME_RE、ENV_KEY_RE 分别约束管理用户、代理名与环境变量键名。
DASH_USER_RE = re.compile(r'^[A-Za-z0-9_.-]{1,64}$')
NAME_RE = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
ENV_KEY_RE = re.compile(r'^[A-Z][A-Z0-9_]{0,63}$')
# ABS_PATH_RE 限定证书类 POSIX 绝对路径字符集，禁止空格、引号、反斜杠与控制字符。
ABS_PATH_RE = re.compile(r'^/[A-Za-z0-9._/-]{1,240}$')
# PLACEHOLDER_RE 识别未替换的大写尖括号占位符；检查时会跳过注释行。
PLACEHOLDER_RE = re.compile(r'<[A-Z][A-Z0-9_]+>')

# DEFAULTS 是四层注入的最低优先级（对应编译期默认常量），只含回环地址和空凭据。
DEFAULTS: Dict[str, Any] = {
    'frp_server': '127.0.0.1',
    'frp_bind_port': 17000,
    'frp_token': '',
    'frps_cert': '/etc/frp/certs/frps.crt',
    'frps_key': '/etc/frp/certs/frps.key',
    'frpc_cert': '/etc/frp/certs/frpc.crt',
    'frpc_key': '/etc/frp/certs/frpc.key',
    'ca_pem': '/etc/frp/certs/ca.crt',
    'tunnel_name': 'cskf-lab-tcp',
    'local_port': 8080,
    'remote_port': 18080,
    'frp_dash_user': 'cskf-viewer',
    'frp_dash_password': '',
    'log_file': './cskf.jsonl',
    'log_level': 'INFO',
}
# ENV_MAP 按 D02 规则把字段名转成大写 CSKF_* 环境变量名。
ENV_MAP = {key: 'CSKF_' + key.upper() for key in DEFAULTS}
# CLI_FLAGS 只映射非凭据字段；token 与 dashboard 口令刻意不开放命令行参数。
CLI_FLAGS = {
    'frp_server': '--frp-server',
    'frp_bind_port': '--frp-bind-port',
    'frps_cert': '--frps-cert',
    'frps_key': '--frps-key',
    'frpc_cert': '--frpc-cert',
    'frpc_key': '--frpc-key',
    'ca_pem': '--ca-pem',
    'tunnel_name': '--tunnel-name',
    'local_port': '--local-port',
    'remote_port': '--remote-port',
    'frp_dash_user': '--frp-dash-user',
    'log_file': '--log-file',
    'log_level': '--log-level',
}


class CardError(Exception):
    """受控错误：携带 D02 退出码 code（0-4）、短码 short 与单行脱敏说明 detail。

    输入 code/short/detail；由 main 统一捕获并写 fatal JSONL 后返回 code。
    业务与校验分支主动抛出本类，避免未分类异常泄漏配置值或栈信息。
    """

    def __init__(self, code: int, short: str, detail: str):
        # 先初始化 Exception 基类消息，再保存结构化退出码与短码字段。
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail
```
条件：见卡头前提；`frp_lab_tool.py` 须在 Python 3.11+ 下以 UTF-8 无 BOM 保存；本段仅声明常量、字典与异常类型，不读写文件、不联网。
检测/噪声：无独立可观测行为，随主流程触发；仅导入 Python 标准库，不产生子进程或网络连接事件。

### 6. `frp_lab_tool.py` 第 2/11 段：D02 JSON Lines 日志与凭据脱敏

本段实现 UTC 毫秒时间戳、文本脱敏、固定字段 JSONL 序列化与 `JsonlLogger`。所有日志行只包含 D02 固定字段和允许的可选字段；`JsonlLogger` 内部维护待脱敏字符串列表（令牌与管理口令），在序列化前统一替换为 `***`，即使子进程错误输出意外带回配置值也不会原样写入日志。

```python
# frp_lab_tool.py 第 2/11 段：D02 JSON Lines 日志与凭据脱敏

def utc_now() -> str:
    """返回 RFC 3339 UTC 毫秒时间戳（带 Z），无输入；只依赖系统时钟，不受本地时区影响。"""
    stamp = datetime.now(timezone.utc)
    # 毫秒固定三位补零，满足 D02 第 4.1 节形如 .123Z 的格式约束。
    return stamp.strftime('%Y-%m-%dT%H:%M:%S.') + '%03dZ' % (stamp.microsecond // 1000)


def scrub(text: str, secrets: Tuple[str, ...] = (), limit: int = 256) -> str:
    """把 text 中的已知秘密替换为 ***，去掉 CR/LF 并截断到 limit 字符；返回单行字符串。

    输入 text 为非字符串时先转 str；空秘密串跳过替换以免把每个字符间隙都插入 ***。
    """
    value = str(text)
    for secret in secrets:
        # 仅替换非空秘密值，防止空串触发无限位置插入。
        if secret:
            value = value.replace(secret, '***')
    # 去除换行与回车并折叠为单行，再按字符上限截断。
    value = value.replace('\r', ' ').replace('\n', ' ')
    return value[:max(1, limit)]


def write_stderr_jsonl(level: str, event: str, rc: int, msg: str,
                       err: Optional[str] = None, secrets: Tuple[str, ...] = ()) -> None:
    """直接向 stderr 写一条 D02 JSONL；用于 logger 尚未建成或初始化失败时的兜底。

    输入均为固定字段候选值；返回 None。stderr 写失败被忽略，不掩盖原始退出码。
    """
    record: Dict[str, Any] = {
        'ts': utc_now(), 'level': level, 'component': 'frpconf', 'event': event,
        'session_id': '', 'task_id': '', 'rc': int(rc),
        'msg': scrub(msg, secrets, 256),
    }
    # err 仅在非空时附加，同样脱敏并限长。
    if err:
        record['err'] = scrub(err, secrets, 256)
    try:
        sys.stderr.write(json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n')
        sys.stderr.flush()
    except OSError:
        # 管道关闭等写日志失败不再抛出，避免覆盖业务退出码。
        pass


class JsonlLogger:
    """D02 JSON Lines 日志器：写 stderr（log_file='-'）或 0600 追加文件，按级别过滤。

    输入 log_file 与 level_name；打开文件权限被拒抛 CardError(4, E_PERM)，其他 I/O 错抛 E_INTERNAL(2)。
    """

    def __init__(self, log_file: str, level_name: str):
        # component 在同一张卡内固定为 frpconf，便于与 frp 原生日志区分。
        self.min_level = LOG_LEVELS[level_name]
        self.secrets: Tuple[str, ...] = ()
        self.stream = sys.stderr
        self.owns_stream = False
        if log_file == '-':
            return
        try:
            # UTF-8 无 BOM、LF 换行、追加写；创建后立即收紧为当前用户 0600。
            self.stream = open(log_file, 'a', encoding='utf-8', newline='\n')
            if os.name == 'posix':
                os.chmod(log_file, 0o600)
            self.owns_stream = True
        except PermissionError:
            raise CardError(4, 'E_PERM', 'log file open denied')
        except OSError:
            raise CardError(2, 'E_INTERNAL', 'log file open failed')

    def add_secret(self, value: str) -> None:
        """登记一个需要在后续所有日志中屏蔽的字符串；空串忽略，无返回值。"""
        if value:
            self.secrets = tuple(self.secrets) + (value,)

    def emit(self, level: str, event: str, rc: int = 0, msg: str = '',
             err: Optional[str] = None, remote_addr: Optional[str] = None,
             bytes_: Optional[int] = None, duration_ms: Optional[int] = None) -> None:
        """输出一条 JSONL；低于 min_level 直接丢弃，可选字段为 None 时省略而不写 null。"""
        if LOG_LEVELS[level] < self.min_level:
            return
        record: Dict[str, Any] = {
            'ts': utc_now(), 'level': level, 'component': 'frpconf', 'event': event,
            'session_id': '', 'task_id': '', 'rc': int(rc),
            'msg': scrub(msg, self.secrets, 256),
        }
        # 可选字段按 D02 第 4.1 节逐一附加；bytes/duration 保留 0 值，用 is not None 判断。
        if err:
            record['err'] = scrub(err, self.secrets, 256)
        if remote_addr is not None:
            record['remote_addr'] = scrub(remote_addr, self.secrets, 64)
        if bytes_ is not None:
            record['bytes'] = max(0, int(bytes_))
        if duration_ms is not None:
            record['duration_ms'] = max(0, int(duration_ms))
        self.stream.write(json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n')
        self.stream.flush()

    def close(self) -> None:
        """只关闭本对象自己打开的文件句柄；stderr 永不关闭，重复调用安全。"""
        if self.owns_stream and self.stream is not None:
            self.stream.close()
            self.owns_stream = False
            self.stream = None
```
条件：见卡头前提；`<LOG_FILE>` 的父目录须已存在且调用者可写，`--selftest` 强制传 `'-'` 不写文件；`close()` 置空流引用后不得再调用 `emit`。
检测/噪声：写日志文件在 Linux 产生文件创建/写入（可配 auditd 文件 watch）；自产 JSONL 只是辅助工具记录，脱敏替换本身不产生额外事件。

### 7. `frp_lab_tool.py` 第 3/11 段：严格 JSON、EnvironmentFile 纯解析与四层合并

本段实现有限制读取文件、严格 JSON 解析（拒重复键/BOM/非 UTF-8/非顶层对象）、`KEY=VALUE` 环境文件的纯解析（不执行 shell）以及 D02 四层配置合并。手动核对服务时，可用同一 `read_env_file` 思路确认 env 文件权限确为 0600，而不是用 `source` 执行它。

```python
# frp_lab_tool.py 第 3/11 段：严格 JSON、EnvironmentFile 纯解析与四层合并

def read_bytes_limited(path: Path, limit: int, what: str) -> bytes:
    """读取普通文件并限制最大字节数；返回原始 bytes。

    文件不存在抛 CardError(1, E_NOT_FOUND)，非普通文件或超限抛 E_VERIFY(3)，拒绝访问抛 E_PERM(4)。
    """
    try:
        st = path.stat()
        if not stat.S_ISREG(st.st_mode):
            raise CardError(1, 'E_ARG', what + ' is not a regular file')
        if st.st_size > limit:
            raise CardError(3, 'E_VERIFY', what + ' exceeds size limit')
        return path.read_bytes()
    except CardError:
        raise
    except FileNotFoundError:
        raise CardError(1, 'E_NOT_FOUND', what + ' not found')
    except PermissionError:
        raise CardError(4, 'E_PERM', what + ' read denied')
    except OSError:
        raise CardError(2, 'E_INTERNAL', what + ' read failed')


def _no_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    """json.loads 的 object_pairs_hook：发现重复键立即抛 E_JSON(3)，不采用后者覆盖前者。"""
    result: Dict[str, Any] = {}
    for key, value in pairs:
        # 重复键按 D02 第 5.2 节归 E_JSON，不静默接受覆盖后的歧义配置。
        if key in result:
            raise CardError(3, 'E_JSON', 'duplicate JSON key in config')
        result[key] = value
    return result


def load_json_file(path: Path, explicit: bool) -> Dict[str, Any]:
    """加载 JSON 配置层；默认文件不存在返回 {}，显式指定不存在抛 E_ARG(1)。

    JSON 语法/BOM/非 UTF-8/非顶层对象/超 1 MiB 抛 E_JSON(3)；字段类型不在此函数判定。
    """
    if not path.exists():
        # 默认 ./cskf.json 不存在时跳过文件层；显式 --config 或 CSKF_CONFIG 缺失按 E_ARG。
        if explicit:
            raise CardError(1, 'E_ARG', 'explicit config file not found')
        return {}
    if path.is_file() and path.stat().st_size > MAX_CFG_BYTES:
        raise CardError(3, 'E_JSON', 'JSON config exceeds 1 MiB')
    raw = read_bytes_limited(path, MAX_CFG_BYTES, 'JSON config')
    # BOM 不被 D02 JSON 允许；先查原始字节再做 UTF-8 严格解码。
    if raw.startswith(b'\xef\xbb\xbf'):
        raise CardError(3, 'E_JSON', 'UTF-8 BOM is not allowed in JSON config')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_no_duplicate_keys)
    except CardError:
        raise
    except (UnicodeDecodeError, ValueError):
        raise CardError(3, 'E_JSON', 'config is not valid UTF-8 JSON')
    if not isinstance(data, dict):
        raise CardError(3, 'E_JSON', 'JSON top level must be an object')
    return data


def parse_env_text(text: str) -> Dict[str, str]:
    """纯解析 systemd EnvironmentFile 的 KEY=VALUE 文本；不执行命令、不展开 shell 变量。

    接受空值 KEY= 与成对单/双引号；拒绝 export 前缀、非法键名、重复键与未配对引号（E_VERIFY/3）。
    """
    result: Dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        # 空行与 # 注释跳过；systemd EnvironmentFile 的 ; 不是注释符，这里也不特判。
        if not line or line.startswith('#'):
            continue
        if line.startswith('export ') or '=' not in line:
            raise CardError(3, 'E_VERIFY', 'invalid EnvironmentFile line format')
        key, value = line.split('=', 1)
        key = key.strip()
        if not ENV_KEY_RE.match(key) or key in result:
            raise CardError(3, 'E_VERIFY', 'invalid or duplicate key in env file')
        if '\x00' in value:
            raise CardError(3, 'E_VERIFY', 'NUL byte in env value')
        # 去掉首尾空白后处理成对引号；单边引号直接拒绝，不猜 shell 转义语义。
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        elif value.startswith(('"', "'")) or value.endswith(('"', "'")):
            raise CardError(3, 'E_VERIFY', 'unbalanced quote in env value')
        result[key] = value
    return result


def read_env_file(path: Path, require_0600: bool = True) -> Dict[str, str]:
    """读取 env 文件并核对 POSIX 权限为 0600；返回解析后的键值字典。

    权限位含组/其他可读时抛 CardError(3, E_VERIFY)；读取拒绝访问抛 E_PERM(4)。
    """
    if os.name == 'posix':
        try:
            mode = stat.S_IMODE(path.stat().st_mode)
        except PermissionError:
            raise CardError(4, 'E_PERM', 'env file stat denied')
        except OSError:
            raise CardError(1, 'E_NOT_FOUND', 'env file not found')
        if require_0600 and mode != 0o600:
            raise CardError(3, 'E_VERIFY', 'env file mode must be 0600')
    raw = read_bytes_limited(path, MAX_CFG_BYTES, 'env file')
    try:
        return parse_env_text(raw.decode('utf-8'))
    except UnicodeDecodeError:
        raise CardError(3, 'E_VERIFY', 'env file is not valid UTF-8')


def merge_config(argv: List[str]) -> Tuple[Dict[str, Any], List[str], Any]:
    """按 命令行 > CSKF_* 环境变量 > JSON > DEFAULTS 合并，返回 (配置, 未知字段名列表, args)。

    命令行解析错误由 build_parser 内的 CardArgumentParser 归一为 CardError(1, E_ARG)。
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    # CSKF_CONFIG 非空同样视为显式指定配置文件，缺失时不能静默跳过。
    env_cfg = os.environ.get('CSKF_CONFIG')
    cfg_path = Path(args.config or env_cfg or './cskf.json')
    explicit = bool(args.config or (env_cfg and env_cfg.strip()))
    file_data = load_json_file(cfg_path, explicit)
    merged = dict(DEFAULTS)
    # 只收编 DEFAULTS 已知键，未知键留作 WARN 计数，不进入后续逻辑。
    merged.update({k: v for k, v in file_data.items() if k in DEFAULTS})
    unknown = sorted(str(k) for k in file_data if k not in DEFAULTS)
    # 环境变量层：空串不覆盖已有值，避免空 CSKF_* 抹掉默认配置。
    for key, env_name in ENV_MAP.items():
        value = os.environ.get(env_name)
        if value:
            merged[key] = value
    # 命令行层只覆盖非 None 参数；CLI_FLAGS 不含 token 与 dashboard 口令。
    for key in CLI_FLAGS:
        value = getattr(args, key, None)
        if value is not None:
            merged[key] = value
    return merged, unknown, args
```
条件：见卡头前提；`parse_env_text` 处理过的值仍是字符串，类型转换统一在 `validate_config` 完成；本段不启动子进程、不修改环境变量。
检测/噪声：只读配置文件/env 文件；读取 0600 文件若审计开启 `open`/`openat` 规则可见进程路径，工具不会把读到的内容写进日志。

### 8. `frp_lab_tool.py` 第 4/11 段：参数解析器与基础类型/路径校验

本段定义把参数错误从 argparse 默认退出码 2 改为 D02 `E_ARG`(1) 的 `CardArgumentParser`，构建命令行解析器，并提供端口、实验室 IP 与证书路径三个纯校验函数。解析器错误不回显原始 argv 片段，防止用户误把令牌写到命令行时被错误消息二次记录。

```python
# frp_lab_tool.py 第 4/11 段：参数解析器与基础类型/路径校验

class CardArgumentParser(argparse.ArgumentParser):
    """自定义 ArgumentParser：未知参数/缺值抛 CardError(1, E_ARG)，--help 仍正常退出 0。"""

    def error(self, message: str) -> None:
        """覆盖 argparse.error：不原样拼接 message，避免把误传的凭据值写进错误输出。"""
        raise CardError(1, 'E_ARG', 'invalid or unsupported command line arguments (see --help)')


def build_parser() -> CardArgumentParser:
    """构造命令行解析器；只声明本工具用到的选项，token 与管理口令不在其中。"""
    parser = CardArgumentParser(
        description='frp 0.65+ isolated lab TOML/systemd template renderer (R-C2X-103)')
    parser.add_argument('--config', help='JSON config path (CSKF_CONFIG)')
    parser.add_argument('--template-dir', default='.', help='directory holding the 4 template files')
    parser.add_argument('--out-dir', default='', help='staging output directory for --render')
    parser.add_argument('--verify-dir', default='', help='existing rendered staging dir to verify')
    parser.add_argument('--bin-dir', default='/usr/local/bin', help='directory containing frps and frpc')
    parser.add_argument('--selftest', action='store_true', help='offline in-memory check, no files written')
    parser.add_argument('--render', action='store_true', help='render templates and 0600 env files to --out-dir')
    parser.add_argument('--skip-systemd', action='store_true', help='skip systemd-analyze verify only')
    # 统一按非凭据映射生成命令行选项；值先以字符串进入合并层，随后由 validate_config 归一。
    for key, flag in CLI_FLAGS.items():
        parser.add_argument(flag, default=None, help='override %s (CSKF_* or JSON also supported)' % key)
    return parser


def as_port(value: Any, field: str, lo: int, hi: int) -> int:
    """把整数或十进制数字字符串解析为 [lo, hi] 内端口；返回 int。

    布尔或错误类型/非数字字符串抛 E_VERIFY(3)；数值越界抛 E_ARG(1)。
    """
    if isinstance(value, bool):
        raise CardError(3, 'E_VERIFY', field + ' must be an integer, not bool')
    if isinstance(value, int):
        port = value
    elif isinstance(value, str) and value.isdigit():
        # 仅纯十进制数字串可解析，拒绝 0x 前缀、空格、负号与小数点。
        port = int(value, 10)
    else:
        raise CardError(3, 'E_VERIFY', field + ' is not a decimal integer')
    if port < lo or port > hi:
        raise CardError(1, 'E_ARG', field + ' out of allowed range')
    return port


def check_lab_ip(value: Any, field: str) -> str:
    """校验 IP 字面量为回环或 RFC1918 私网地址；返回原字符串。

    非字符串/IP 格式错抛 E_VERIFY(3)；0.0.0.0、公网、组播或 IPv6 非 ::1 地址抛 E_ARG(1)。
    """
    if not isinstance(value, str):
        raise CardError(3, 'E_VERIFY', field + ' must be an IP string')
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        raise CardError(1, 'E_ARG', field + ' must be an IP literal without port or scheme')
    if ip.is_unspecified or ip.is_multicast:
        raise CardError(1, 'E_ARG', field + ' must not be wildcard or multicast')
    if ip.is_loopback:
        return value
    if isinstance(ip, ipaddress.IPv4Address) and any(ip in net for net in RFC1918_NETS):
        return value
    # 其余地址（含公网 IPv4/IPv6 与非回环 IPv6）不符合本卡示例边界，直接拒绝。
    raise CardError(1, 'E_ARG', field + ' must be loopback or RFC1918 IPv4 in this lab card')


def check_abs_path(value: Any, field: str) -> str:
    """校验证书/密钥/CA 路径为安全的 POSIX 绝对路径；返回路径字符串。

    类型错误抛 E_VERIFY(3)；相对路径、引号/控制字符、`..` 段或位于服务隐藏目录下抛 E_ARG(1)。
    """
    if not isinstance(value, str):
        raise CardError(3, 'E_VERIFY', field + ' must be a path string')
    if not ABS_PATH_RE.match(value) or '//' in value:
        raise CardError(1, 'E_ARG', field + ' is not a safe POSIX absolute path')
    if '..' in value.split('/'):
        raise CardError(1, 'E_ARG', field + ' must not contain .. segments')
    # /root、/home、/run/user 被 ProtectHome 隐藏；/tmp、/var/tmp 被 PrivateTmp 隔离；
    # /run 下运行时 tmpfs 文件也不作为持久证书分发位置，统一在配置层提前拒绝。
    for prefix in ('/root', '/home', '/tmp', '/var/tmp', '/run'):
        if value == prefix or value.startswith(prefix + '/'):
            raise CardError(1, 'E_ARG', field + ' is hidden or non-persistent under unit sandbox')
    return value
```
条件：见卡头前提；`build_parser` 的 `--help` 通过 argparse `SystemExit(0)` 直接退出 0，`main` 只用 `except Exception` 捕获异常，不会把 `--help` 转成错误。
检测/噪声：纯内存参数与字符串校验，无文件、进程或网络事件；参数解析失败只写一条脱敏 `fatal` JSONL，不回显未知参数值。

### 9. `frp_lab_tool.py` 第 5/11 段：合并后配置校验与 0600 环境文件文本生成

本段把 `validate_config` 作为所有落盘与运行前的唯一入口，归一化端口并交叉检查路径不重复、令牌与口令字符集、日志字段合法。`render_env_texts` 产出标准的两行或一行 `KEY=VALUE` 文本（LF 结尾），供 `write_staging` 以 0600 落盘，或直接交给 `parse_env_text` 做内存验证。

```python
# frp_lab_tool.py 第 5/11 段：合并后配置校验与 0600 环境文件文本生成

def validate_config(cfg: Dict[str, Any], require_secrets: bool = True) -> Dict[str, Any]:
    """校验并归一合并后的配置字典；返回不修改输入对象的新字典。

    格式/枚举/范围/缺失凭据抛 E_ARG(1)；字段类型或数字词法错误抛 E_VERIFY(3)。
    require_secrets=False 仅供 --selftest，允许令牌或口令为空并在自检内用合成值替代。
    """
    out = dict(cfg)
    # 服务端地址同时作为 frps bindAddr 与 frpc serverAddr，强制回环或 RFC1918 私网 IP。
    out['frp_server'] = check_lab_ip(out['frp_server'], 'frp_server')
    # 绑定与远端映射端口必须 >=1024，保证 Unit=frp 无 CAP_NET_BIND_SERVICE 也能监听。
    out['frp_bind_port'] = as_port(out['frp_bind_port'], 'frp_bind_port', 1024, 65535)
    out['remote_port'] = as_port(out['remote_port'], 'remote_port', 1024, 65535)
    # localPort 只被 frpc 主动 connect，不用于本服务 bind，故允许 1-65535 内的本地测试服务端口。
    out['local_port'] = as_port(out['local_port'], 'local_port', 1, 65535)
    if out['frp_bind_port'] == out['remote_port']:
        raise CardError(1, 'E_ARG', 'frp_bind_port and remote_port must differ')
    # 令牌与管理口令校验；不在错误消息中拼入凭据原文或长度以外的内容。
    token = out['frp_token']
    if not isinstance(token, str):
        raise CardError(3, 'E_VERIFY', 'frp_token must be a string')
    if token and not TOKEN_RE.match(token):
        raise CardError(1, 'E_ARG', 'frp_token must be 16-256 chars of [A-Za-z0-9._~-]')
    if require_secrets and not token:
        raise CardError(1, 'E_ARG', 'frp_token is required (use CSKF_FRP_TOKEN or frp_token)')
    dash_pass = out['frp_dash_password']
    if not isinstance(dash_pass, str):
        raise CardError(3, 'E_VERIFY', 'frp_dash_password must be a string')
    if dash_pass and not DASH_PASS_RE.match(dash_pass):
        raise CardError(1, 'E_ARG', 'frp_dash_password must be 16-128 safe chars')
    if require_secrets and not dash_pass:
        raise CardError(1, 'E_ARG', 'frp_dash_password is required for enabled webServer')
    # 管理用户名与代理名限定安全字符集，避免破坏 TOML、journal 检索与 curl 参数边界。
    if not isinstance(out['frp_dash_user'], str) or not DASH_USER_RE.match(out['frp_dash_user']):
        raise CardError(1, 'E_ARG', 'frp_dash_user format invalid')
    if not isinstance(out['tunnel_name'], str) or not NAME_RE.match(out['tunnel_name']):
        raise CardError(1, 'E_ARG', 'tunnel_name format invalid')
    # 五类证书/密钥/CA 路径必须互不相同，防止把 CA 证书误指成私钥或覆盖同名文件。
    for field in ('frps_cert', 'frps_key', 'frpc_cert', 'frpc_key', 'ca_pem'):
        out[field] = check_abs_path(out[field], field)
    cert_fields = ('frps_cert', 'frps_key', 'frpc_cert', 'frpc_key', 'ca_pem')
    if len({out[k] for k in cert_fields}) != len(cert_fields):
        raise CardError(1, 'E_ARG', 'certificate and key paths must be distinct')
    # 日志级别与日志路径校验：log_file 允许 '-' 或不含换行/NUL 的普通路径。
    if not isinstance(out['log_level'], str) or out['log_level'] not in LOG_LEVELS:
        raise CardError(1, 'E_ARG', 'log_level must be DEBUG/INFO/WARN/ERROR')
    if not isinstance(out['log_file'], str) or not out['log_file'] or any(
            ch in out['log_file'] for ch in ('\x00', '\r', '\n')):
        raise CardError(1, 'E_ARG', 'log_file path invalid')
    return out


def render_env_texts(cfg: Dict[str, Any]) -> Dict[str, str]:
    """根据已校验非空凭据生成 frps.env 与 frpc.env 文本；不读取外部文件。

    输入 cfg 必须已通过 require_secrets=True 校验；返回以 LF 结尾的字符串字典，无其他副作用。
    """
    # 值字符集已由 validate_config 限制在 [A-Za-z0-9._~-]，无需也不加引号。
    frps_lines = [
        'FRP_TOKEN=' + cfg['frp_token'],
        'FRP_DASH_USER=' + cfg['frp_dash_user'],
        'FRP_DASH_PASSWORD=' + cfg['frp_dash_password'],
    ]
    # frpc 只引用 FRP_TOKEN，不接收管理面板凭据，落实最小环境暴露。
    frpc_lines = ['FRP_TOKEN=' + cfg['frp_token']]
    return {
        'frps.env': '\n'.join(frps_lines) + '\n',
        'frpc.env': '\n'.join(frpc_lines) + '\n',
    }
```
条件：见卡头前提；`validate_config` 不检查证书文件是否存在或证书链是否有效（证书存在性与有效性留给部署后 `frps verify`/`openssl verify`），也不测试端口当前是否被占用。
检测/噪声：纯内存校验与字符串拼接，无独立系统事件；参数失败在 `main` 汇聚为一条 `fatal`（rc=1 或 3），不输出凭据原文。

### 10. `frp_lab_tool.py` 第 6/11 段：模板与暂存文件读取、占位符渲染和 Go 模板展开

本段负责从 `--template-dir` 或 `--verify-dir` 读取 4 个模板/配置文件与 2 个 env 文本，完成非凭据 `<...>` 替换和模拟 frp 原生 `{{ .Envs.* }}` 展开。渲染器只替换尖括号占位符，保留双花括号环境模板交给 frp 或模拟展开函数处理；任何非注释行残留 `<UPPER>` 占位符都会被拒绝。

```python
# frp_lab_tool.py 第 6/11 段：模板与暂存文件读取、占位符渲染和 Go 模板展开

def read_text_utf8(path: Path, what: str) -> str:
    """读取 UTF-8 无 BOM 文本；BOM 或非 UTF-8 抛 CardError(3, E_VERIFY)，其余错误透传读取助手。"""
    raw = read_bytes_limited(path, MAX_TEMPLATE_BYTES, what)
    if raw.startswith(b'\xef\xbb\xbf'):
        raise CardError(3, 'E_VERIFY', what + ' must not have UTF-8 BOM')
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        raise CardError(3, 'E_VERIFY', what + ' is not valid UTF-8')


def load_templates(template_dir: str) -> Dict[str, str]:
    """从模板目录读取 4 个固定文件名模板；返回 {文件名: 文本} 字典。

    template_dir 不是目录抛 E_ARG(1)；缺文件/非 UTF-8/超限抛 E_NOT_FOUND(1) 或 E_VERIFY(3)。
    """
    base = Path(template_dir)
    if not base.is_dir():
        raise CardError(1, 'E_ARG', '--template-dir is not an existing directory')
    result: Dict[str, str] = {}
    for name in TEMPLATE_FILES:
        result[name] = read_text_utf8(base / name, 'template ' + name)
    return result


def read_stage_bundle(stage_dir: str) -> Tuple[Dict[str, str], Dict[str, str]]:
    """从已渲染暂存目录读取 4 个配置文件与 2 个 env 原文；用于 --verify-dir 静态核对。"""
    base = Path(stage_dir)
    if not base.is_dir():
        raise CardError(1, 'E_ARG', '--verify-dir is not an existing directory')
    files = {name: read_text_utf8(base / name, 'rendered ' + name) for name in TEMPLATE_FILES}
    env_texts = {name: read_text_utf8(base / name, name) for name in ('frps.env', 'frpc.env')}
    return files, env_texts


def unreplaced_tokens(text: str) -> List[str]:
    """返回非注释行中残留的大写尖括号占位符（排序去重）；空列表表示全部替换完成。"""
    found = set()
    for line in text.splitlines():
        stripped = line.strip()
        # TOML、systemd 模板注释分别以 # 开头，INI 兼容 ; 注释；注释里的说明占位符不算残留。
        if not stripped or stripped.startswith('#') or stripped.startswith(';'):
            continue
        found.update(PLACEHOLDER_RE.findall(stripped))
    return sorted(found)


def render_templates(templates: Dict[str, str], cfg: Dict[str, Any]) -> Dict[str, str]:
    """把非凭据 <...> 映射替换进 4 个模板；保留 frp 原生 {{ .Envs.* }} 不替换。

    返回新字典，不修改输入 templates；残留占位符抛 E_VERIFY(3)，缺失模板键抛 E_ARG(1)。
    """
    if any(name not in templates for name in TEMPLATE_FILES):
        raise CardError(1, 'E_ARG', 'missing one of the four required templates')
    # 字符串型占位符与整型端口统一显式转十进制文本；token 故意不在映射表中。
    mapping = {
        '<FRP_SERVER>': str(cfg['frp_server']),
        '<FRP_BIND_PORT>': str(int(cfg['frp_bind_port'])),
        '<FRPS_CERT>': str(cfg['frps_cert']),
        '<FRPS_KEY>': str(cfg['frps_key']),
        '<FRPC_CERT>': str(cfg['frpc_cert']),
        '<FRPC_KEY>': str(cfg['frpc_key']),
        '<CA_PEM>': str(cfg['ca_pem']),
        '<TUNNEL_NAME>': str(cfg['tunnel_name']),
        '<LOCAL_PORT>': str(int(cfg['local_port'])),
        '<REMOTE_PORT>': str(int(cfg['remote_port'])),
    }
    rendered: Dict[str, str] = {}
    for name in TEMPLATE_FILES:
        text = templates[name]
        # 依次替换每个已知占位符；模板不含嵌套尖括号，直接 replace 语义确定。
        for token, value in mapping.items():
            text = text.replace(token, value)
        leftover = unreplaced_tokens(text)
        if leftover:
            # 错误消息只列占位符名字（非秘密值），便于读者定位漏改字段。
            raise CardError(3, 'E_VERIFY', '%s has unreplaced placeholders: %s' % (name, ','.join(leftover)))
        rendered[name] = text
    # 确认 frp 原生环境模板在服务端与客户端配置里原样保留，未被外部渲染器误展开。
    expect(frps_has_env_token(rendered['frps.toml']), 'frps.toml must keep Envs.FRP_TOKEN template')
    expect('{{ .Envs.FRP_TOKEN }}' in rendered['frpc.toml'], 'frpc.toml must keep Envs.FRP_TOKEN template')
    return rendered


def frps_has_env_token(text: str) -> bool:
    """小辅助断言：服务端令牌行恰为一次 frp Envs.FRP_TOKEN 模板引用；返回布尔值。"""
    return text.count('auth.token = "{{ .Envs.FRP_TOKEN }}"') == 1


def expand_env_template(text: str, env_values: Dict[str, str]) -> str:
    """用 env_values 展开本卡三个已知 Go 模板表达式，供离线 tomllib 语法/结构核对。

    不实现通用 Go template 语法；遇到其他未识别的 {{ 或 }} 立即抛 E_VERIFY(3) 而不猜测执行。
    """
    tokens = {
        '{{ .Envs.FRP_TOKEN }}': env_values.get('FRP_TOKEN', ''),
        '{{ .Envs.FRP_DASH_USER }}': env_values.get('FRP_DASH_USER', ''),
        '{{ .Envs.FRP_DASH_PASSWORD }}': env_values.get('FRP_DASH_PASSWORD', ''),
    }
    expanded = text
    for source, value in tokens.items():
        expanded = expanded.replace(source, value)
    if '{{' in expanded or '}}' in expanded:
        raise CardError(3, 'E_VERIFY', 'unresolved or unsupported Go template directive')
    return expanded
```
条件：见卡头前提；`render_templates` 调用的小辅助函数 `expect` 与 `frps_has_env_token` 在同模块后段定义，模块加载完成后调用时均可解析；读取目录只需读权限，不需要 root。
检测/噪声：纯文件读与内存替换，不创建网络连接；错误日志只记录残留占位符名，不回显模板全文或 env 值。

### 11. `frp_lab_tool.py` 第 7/11 段：断言辅助与 systemd 单元策略核对

本段提供统一抛 `E_VERIFY` 的 `expect`、把单元文件解析为「(段, 键) → 值列表」的解析器（允许检测重复指令），以及 `assert_unit_policy`。策略核对精确匹配清单要求的 `ExecStart`、`EnvironmentFile`、`Restart` 和沙箱指令，并拒绝把凭据或 `-` 前缀可选环境文件引入单元。

```python
# frp_lab_tool.py 第 7/11 段：断言辅助与 systemd 单元策略核对

def expect(condition: bool, message: str) -> None:
    """条件为假时抛 CardError(3, E_VERIFY, message)；message 只写固定说明，不含秘密值。"""
    if not condition:
        raise CardError(3, 'E_VERIFY', message)


def parse_unit_pairs(text: str) -> Dict[Tuple[str, str], List[str]]:
    """解析 systemd INI 的段与 Key=Value 行；同键多次出现全部保留在列表中供调用方核对。

    段名与键名保留大小写（systemd 指令大小写敏感）；无等号非注释行或空段名抛 E_VERIFY(3)。
    """
    section = ''
    result: Dict[Tuple[str, str], List[str]] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or line.startswith(';'):
            continue
        # [Unit]/[Service]/[Install] 段头单独识别，出现未知段名由上层策略断言拒绝。
        if line.startswith('[') and line.endswith(']'):
            section = line[1:-1].strip()
            if not section:
                raise CardError(3, 'E_VERIFY', 'empty section name in systemd unit')
            continue
        if '=' not in line or not section:
            raise CardError(3, 'E_VERIFY', 'malformed line or key outside section in unit')
        key, value = line.split('=', 1)
        pair = (section, key.strip())
        # systemd 用重复赋值或空赋值重置列表指令；这里保留全部原始值以便检查恰好一条。
        result.setdefault(pair, []).append(value.strip())
    return result


def unit_single(pairs: Dict[Tuple[str, str], List[str]], section: str, key: str) -> str:
    """取出 (section, key) 的唯一值；缺失或重复定义均抛 E_VERIFY(3)。"""
    values = pairs.get((section, key), [])
    # systemd 允许多值指令叠加，但本卡安全基线中的关键指令必须恰好写一次，避免歧义。
    expect(len(values) == 1, 'unit directive %s.%s must appear exactly once' % (section, key))
    return values[0]


def assert_unit_policy(unit_text: str, binary: str, config_file: str,
                       env_file: str, identifier: str) -> None:
    """核对单个单元的安全与调用链策略；全部通过返回 None，否则抛 CardError(3, E_VERIFY)。

    输入 unit_text 为完整单元文本，binary 为 frps 或 frpc，其余参数为期望的固定配置/环境路径。
    """
    pairs = parse_unit_pairs(unit_text)
    # 只允许 Unit、Service、Install 三个段，禁止混入 drop-in 之外的陌生配置段。
    allowed_sections = {'Unit', 'Service', 'Install'}
    seen_sections = {sec for (sec, _key) in pairs.keys()}
    expect(seen_sections.issubset(allowed_sections), 'unexpected section in unit')
    # [Unit] 启动顺序与限流边界逐项核对，避免改配置时误删 StartLimit 造成重启风暴。
    expect(unit_single(pairs, 'Unit', 'StartLimitIntervalSec') == '60', 'StartLimitIntervalSec must be 60')
    expect(unit_single(pairs, 'Unit', 'StartLimitBurst') == '5', 'StartLimitBurst must be 5')
    # [Service] 身份与固定命令行：User/Group 均为 frp，ExecStart 与清单逐字一致。
    expect(unit_single(pairs, 'Service', 'Type') == 'simple', 'Type must be simple')
    expect(unit_single(pairs, 'Service', 'User') == 'frp', 'User must be frp')
    expect(unit_single(pairs, 'Service', 'Group') == 'frp', 'Group must be frp')
    expected_exec = '/usr/local/bin/%s -c %s' % (binary, config_file)
    exec_line = unit_single(pairs, 'Service', 'ExecStart')
    expect(exec_line == expected_exec, 'ExecStart must equal ' + expected_exec)
    # EnvironmentFile 必须指向对应 0600 文件且不带 - 可选前缀，否则缺令牌时也会启动。
    env_line = unit_single(pairs, 'Service', 'EnvironmentFile')
    expect(env_line == env_file and not env_line.startswith('-'), 'EnvironmentFile mismatch or optional')
    # 重启策略按清单精确核对；Restart=always 会在 systemctl stop 之外引起非预期拉起，故拒绝。
    expect(unit_single(pairs, 'Service', 'Restart') == 'on-failure', 'Restart must be on-failure')
    expect(unit_single(pairs, 'Service', 'RestartSec') == '5', 'RestartSec must be 5')
    # 沙箱与能力指令：逐项比对精确字符串，覆盖 NoNewPrivileges、ProtectSystem 与网络边界。
    exact_service = {
        'NoNewPrivileges': 'true',
        'ProtectSystem': 'strict',
        'ProtectHome': 'true',
        'PrivateTmp': 'true',
        'PrivateDevices': 'true',
        'ProtectKernelTunables': 'true',
        'ProtectKernelModules': 'true',
        'ProtectControlGroups': 'true',
        'CapabilityBoundingSet': '',
        'RestrictAddressFamilies': 'AF_INET AF_INET6 AF_UNIX',
        'LimitNOFILE': '65535',
        'StandardOutput': 'journal',
        'StandardError': 'journal',
        'SyslogIdentifier': identifier,
    }
    for key, expected_value in exact_service.items():
        expect(unit_single(pairs, 'Service', key) == expected_value, 'service policy mismatch: ' + key)
    # 禁止开启 PrivateNetwork（会切断回环测试服务与外联），禁止在 ExecStart 中带 token 参数。
    if ('Service', 'PrivateNetwork') in pairs:
        raise CardError(3, 'E_VERIFY', 'PrivateNetwork must not be enabled for frp tunnel lab')
    lowered_exec = exec_line.lower()
    expect('token' not in lowered_exec and 'password' not in lowered_exec, 'secret flag found in ExecStart')
    # [Install] 目标段核对，保证 enable 时挂在 multi-user.target 下。
    expect(unit_single(pairs, 'Install', 'WantedBy') == 'multi-user.target', 'WantedBy must be multi-user.target')
```
条件：见卡头前提；`assert_unit_policy` 只检查静态文本，不替代 `systemd-analyze verify` 的版本兼容性检查（不同发行版 systemd 对个别加固指令支持度不同，低版本遇到未知指令通常告警并忽略，须看 `systemd-analyze` 输出确认）。
检测/噪声：纯内存解析与字符串比较；不会读取单元引用的 `/etc/frp/*.env` 或执行 `ExecStart`。

### 12. `frp_lab_tool.py` 第 8/11 段：渲染结果 TOML 结构、作用域与跨端一致性核对

本段把 `render_env_texts` 的 env 文本重新解析回字典，用它展开 TOML 中的 `{{ .Envs.* }}` 后交给 `tomllib.loads`，再断言服务端/客户端字段、端口关系、`[[proxies]]` 作用域、令牌确实未落盘到 TOML 以及两个 systemd 单元策略。传入 `expected=None` 时只做内部自洽核对，供 `--verify-dir` 独立验证已有暂存目录使用。

```python
# frp_lab_tool.py 第 8/11 段：渲染结果 TOML 结构、作用域与跨端一致性核对

def _load_toml_checked(text: str, label: str) -> Dict[str, Any]:
    """把已展开环境模板的 TOML 文本交给 tomllib；语法错误统一归 CardError(3, E_VERIFY)。"""
    try:
        obj = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        raise CardError(3, 'E_VERIFY', label + ' is not valid TOML after env expansion')
    expect(isinstance(obj, dict), label + ' TOML root must be a table')
    return obj


def _tls_table(cfg_obj: Dict[str, Any], label: str) -> Dict[str, Any]:
    """取出嵌套的 transport.tls 表；若缺表或类型不对立即抛 E_VERIFY。"""
    transport = cfg_obj.get('transport')
    expect(isinstance(transport, dict), label + ' transport table missing')
    tls = transport.get('tls')
    expect(isinstance(tls, dict), label + ' transport.tls table missing')
    return tls


def check_rendered_set(files: Dict[str, str], env_texts: Dict[str, str],
                       expected: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
    """核对 4 个配置文件与 2 个 env 文本的一致性和安全边界；通过返回计数摘要字典。

    失败抛 CardError(3, E_VERIFY)（或 env 解析的同类错误）；不打印 token、口令或私钥内容。
    expected 非空时再逐项核对是否等于本次合并配置 cfg 的期望值。
    """
    expect(set(TEMPLATE_FILES).issubset(files.keys()), 'four rendered config files required')
    frps_env = parse_env_text(env_texts.get('frps.env', ''))
    frpc_env = parse_env_text(env_texts.get('frpc.env', ''))
    # 两端 FRP_TOKEN 必须存在、符合字符集且完全一致；否则运行期必然鉴权失败。
    token_s = frps_env.get('FRP_TOKEN', '')
    token_c = frpc_env.get('FRP_TOKEN', '')
    expect(bool(token_s) and TOKEN_RE.match(token_s) is not None, 'FRP_TOKEN missing or unsafe charset')
    expect(token_s == token_c, 'FRP_TOKEN in frps.env and frpc.env do not match')
    # 管理凭据只在 frps.env 中存在并被 TOML 引用；frpc.env 不应携带 dashboard 口令。
    expect('FRP_DASH_PASSWORD' not in frpc_env, 'frpc.env must not contain dashboard credentials')
    dash_user = frps_env.get('FRP_DASH_USER', '')
    dash_pass = frps_env.get('FRP_DASH_PASSWORD', '')
    expect(bool(DASH_USER_RE.match(dash_user)) and bool(DASH_PASS_RE.match(dash_pass)),
           'dashboard user/password missing or invalid')
    # 先用原始模板（{{...}} 在引号内本身也是合法 TOML 字符串）检查语法，再用展开值复核。
    _load_toml_checked(files['frps.toml'], 'frps.toml raw')
    _load_toml_checked(files['frpc.toml'], 'frpc.toml raw')
    frps = _load_toml_checked(expand_env_template(files['frps.toml'], frps_env), 'frps.toml')
    frpc = _load_toml_checked(expand_env_template(files['frpc.toml'], frpc_env), 'frpc.toml')
    # 服务端核心项：bindPort、proxyBindAddr、token、强制 TLS、三张证书/CA 路径。
    expect(frps.get('bindPort') == frpc.get('serverPort'), 'frps bindPort != frpc serverPort')
    expect(frps.get('bindAddr') == frpc.get('serverAddr'), 'frps bindAddr != frpc serverAddr')
    expect(frps.get('proxyBindAddr') == '127.0.0.1', 'proxyBindAddr must be 127.0.0.1')
    auth_s = frps.get('auth', {})
    auth_c = frpc.get('auth', {})
    expect(isinstance(auth_s, dict) and auth_s.get('method') == 'token', 'frps auth.method must be token')
    expect(isinstance(auth_c, dict) and auth_c.get('method') == 'token', 'frpc auth.method must be token')
    expect(auth_s.get('token') == token_s and auth_c.get('token') == token_c, 'rendered token mismatch')
    tls_s = _tls_table(frps, 'frps')
    tls_c = _tls_table(frpc, 'frpc')
    # tls.force 必须是布尔 True（不是字符串 "true"）；mTLS 五项路径与 env 令牌互不覆盖。
    expect(tls_s.get('force') is True and tls_c.get('force') is True, 'transport.tls.force must be true')
    expect(tls_s.get('certFile') and tls_s.get('keyFile') and tls_s.get('trustedCaFile'),
           'frps tls certFile/keyFile/trustedCaFile required')
    expect(tls_c.get('trustedCaFile') == tls_s.get('trustedCaFile'), 'both sides must trust same CA_PEM')
    expect(tls_c.get('certFile') and tls_c.get('keyFile'), 'mTLS client certFile/keyFile required')
    # webServer 仅回环监听；日志不写文件路径以兼容 ProtectSystem=strict。
    web = frps.get('webServer', {})
    expect(isinstance(web, dict) and web.get('addr') == '127.0.0.1', 'webServer.addr must be loopback')
    web_port = web.get('port')
    expect(isinstance(web_port, int) and not isinstance(web_port, bool) and 1024 <= web_port <= 65535,
           'webServer.port must be integer in 1024..65535')
    expect(web.get('user') == dash_user and web.get('password') == dash_pass, 'webServer auth env mismatch')
    expect('to' not in frps.get('log', {}) and 'to' not in frpc.get('log', {}), 'log.to file must be omitted')
    # 客户端 loginFailExit 必须为布尔 False；[[proxies]] 恰好一条 TCP 映射且未吞入根级键。
    expect(frpc.get('loginFailExit') is False, 'loginFailExit must be boolean false')
    proxies = frpc.get('proxies')
    expect(isinstance(proxies, list) and len(proxies) == 1, 'frpc proxies must have exactly one entry')
    proxy = proxies[0]
    expect(isinstance(proxy, dict), 'proxy entry must be a TOML table')
    expect(proxy.get('type') == 'tcp' and proxy.get('localIP') == '127.0.0.1', 'proxy must be tcp on 127.0.0.1')
    for port_key in ('localPort', 'remotePort'):
        val = proxy.get(port_key)
        expect(isinstance(val, int) and not isinstance(val, bool) and 1 <= val <= 65535,
               'proxy %s must be integer port' % port_key)
    expect(proxy['remotePort'] != frps['bindPort'], 'proxy remotePort collides with frps bindPort')
    leaked_root = {'bindPort', 'serverPort', 'auth', 'transport', 'webServer'} & set(proxy.keys())
    expect(not leaked_root, 'root keys accidentally placed after [[proxies]]')
    # 秘密零落盘断言：渲染后的 TOML 与单元文本中绝不能包含令牌或管理口令原文。
    for name in TEMPLATE_FILES:
        expect(token_s not in files[name] and dash_pass not in files[name], 'secret leaked into ' + name)
    # systemd 两个单元按各自角色执行同一策略断言。
    assert_unit_policy(files['frps.service'], 'frps', '/etc/frp/frps.toml', '/etc/frp/frps.env', 'frps')
    assert_unit_policy(files['frpc.service'], 'frpc', '/etc/frp/frpc.toml', '/etc/frp/frpc.env', 'frpc')
    # expected 提供时核对占位符渲染确实来自本次合并配置，防止串用旧目录文件。
    if expected is not None:
        expect(frps['bindAddr'] == expected['frp_server'], 'rendered server address differs from config')
        expect(frps['bindPort'] == expected['frp_bind_port'], 'rendered bind port differs from config')
        expect(proxy['localPort'] == expected['local_port'], 'rendered local_port differs from config')
        expect(proxy['remotePort'] == expected['remote_port'], 'rendered remote_port differs from config')
        expect(proxy['name'] == expected['tunnel_name'], 'rendered tunnel name differs from config')
        expect(tls_s['certFile'] == expected['frps_cert'] and tls_s['keyFile'] == expected['frps_key'],
               'rendered frps certificate paths differ from config')
        expect(tls_c['certFile'] == expected['frpc_cert'] and tls_c['keyFile'] == expected['frpc_key'],
               'rendered frpc certificate paths differ from config')
        expect(tls_s['trustedCaFile'] == expected['ca_pem'], 'rendered CA path differs from config')
    return {'toml_files': 2, 'unit_files': 2, 'env_files': 2}
```
条件：见卡头前提；`files` 必须是已把非凭据 `<...>` 替换后的文本（原始未渲染模板会因端口残留占位符触发 TOML 解析失败而正确地报错），`env_texts` 中的口令与令牌已通过 `validate_config` 或同等字符集约束。
检测/噪声：纯内存 `tomllib` 解析与字符串比对，不执行 frp 二进制、不监听端口；失败时由 `main` 写一条 `rc=3` 的 `fatal` JSONL，不包含证书或令牌值。

### 13. `frp_lab_tool.py` 第 9/11 段：原子写出暂存文件与纯离线 `--selftest`

本段实现 `write_staging`（先全部在内存校验通过，再写到非系统目录，`.env` 用 0600）和 `run_selftest`（缺省用内存合成令牌与口令完成全流程，不落盘、不建套接字、不调子进程）。`--selftest` 还会做一个负向断言，确认带 `export` 的环境文件会被拒绝。

```python
# frp_lab_tool.py 第 9/11 段：原子写出暂存文件与纯离线 --selftest

def write_staging(out_dir: str, files: Dict[str, str],
                  env_texts: Dict[str, str]) -> List[str]:
    """把 6 个已验证文件原子写入暂存目录；返回写入的文件名列表。

    拒绝写入 /、/etc、/usr 等系统目录根层（防误覆盖真实服务配置）；
    PermissionError 归 E_PERM(4)，其他文件系统错误归 E_INTERNAL(2)。
    """
    dest = Path(out_dir).resolve()
    # 系统关键目录根层禁止作为暂存输出；用户自建子目录（如 /tmp 下专用目录）允许使用。
    protected = {Path(p).resolve() for p in (
        '/', '/etc', '/usr', '/var', '/boot', '/bin', '/sbin', '/lib', '/lib64')}
    if dest in protected:
        raise CardError(1, 'E_ARG', 'refusing to write staging directly into a system directory')
    merged_files = dict(files)
    merged_files.update(env_texts)
    written: List[str] = []
    try:
        os.makedirs(str(dest), mode=0o700, exist_ok=True)
        if not dest.is_dir():
            raise CardError(1, 'E_ARG', '--out-dir exists but is not a directory')
        for name in sorted(merged_files):
            # env 文件含令牌与口令，写盘权限固定 0600；配置文件在暂存目录用 0644，部署时收紧。
            mode = 0o600 if name.endswith('.env') else 0o644
            target = dest / name
            # 先写同目录临时文件并设权限，再 os.replace 原子替换，避免中途断电留下半文件。
            fd, tmp_path = tempfile.mkstemp(prefix='.frp-lab-', dir=str(dest))
            try:
                with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
                    handle.write(merged_files[name])
                if os.name == 'posix':
                    os.chmod(tmp_path, mode)
                os.replace(tmp_path, str(target))
            finally:
                # 若中途异常，临时文件仍存在则删除；成功 replace 后路径已不存在。
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
            written.append(name)
    except CardError:
        raise
    except PermissionError:
        raise CardError(4, 'E_PERM', 'staging directory write permission denied')
    except OSError:
        raise CardError(2, 'E_INTERNAL', 'staging directory write failed')
    return written


def run_selftest(template_dir: str, cfg: Dict[str, Any], logger: JsonlLogger) -> int:
    """执行纯离线自检：读模板、内存渲染、env/TOML/unit 断言与负向 env 检查；返回 0。

    输入 template_dir 与已通过 require_secrets=False 的 cfg；不写文件、不打开套接字、不启子进程。
    """
    # 复制 cfg 后在副本内注入合成测试凭据，避免污染原始配置字典或调用方环境。
    work_cfg = dict(cfg)
    synthetic = 0
    if not work_cfg['frp_token']:
        work_cfg['frp_token'] = 'synthetic-test-token-0123456789abcdef'
        synthetic = 1
    if not work_cfg['frp_dash_password']:
        work_cfg['frp_dash_password'] = 'synthetic-dash-password-0123456789'
        synthetic = 1
    # 用 require_secrets=True 重新校验合成后的完整配置，确保自检覆盖与真实渲染同一校验分支。
    work_cfg = validate_config(work_cfg, require_secrets=True)
    logger.add_secret(work_cfg['frp_token'])
    logger.add_secret(work_cfg['frp_dash_password'])
    templates = load_templates(template_dir)
    files = render_templates(templates, work_cfg)
    env_texts = render_env_texts(work_cfg)
    summary = check_rendered_set(files, env_texts, work_cfg)
    # 负向检查：验证 parse_env_text 确实拒绝 shell export 写法而非悄悄忽略。
    rejected_export = False
    try:
        parse_env_text('export FRP_TOKEN=bad\n')
    except CardError:
        rejected_export = True
    expect(rejected_export, 'negative check failed: export line was not rejected')
    total_bytes = sum(len(v.encode('utf-8')) for v in list(files.values()) + list(env_texts.values()))
    logger.emit('INFO', 'selftest.ok', rc=0,
                msg='offline template and unit checks passed', bytes_=total_bytes)
    # stdout 摘要只含计数与模式位，不含模板目录名、路径或任何凭据。
    print('selftest ok: toml=%d units=%d env_files=%d synthetic_secrets=%d no_network=1'
          % (summary['toml_files'], summary['unit_files'], summary['env_files'], synthetic))
    return 0
```
条件：见卡头前提；`write_staging` 只写 `--out-dir` 下的 6 个固定文件名，若目录中已有同名文件会被原子替换（部署前如需保留旧版本先自行备份）；`--selftest` 只读 `--template-dir`。
检测/噪声：`--selftest` 不创建文件，只产生 stderr 上的 `selftest.ok`；`--render` 写暂存文件会触发文件创建/改名审计（如 Sysmon for Linux 文件事件或 auditd watch），`.env` 权限为 0600 而非 0644。

### 14. `frp_lab_tool.py` 第 10/11 段：官方 `frps verify`、`frpc verify` 与 `systemd-analyze verify` 封装

本段在不使用 shell 的前提下调用三个官方校验命令：先把 0600 `frps.env`/`frpc.env` 解析成环境字典注入对应子进程，使 frp 原生模板拿到正确的 `FRP_TOKEN`，再做超时与脱敏控制。`--skip-systemd` 只跳过 `systemd-analyze verify`（例如在非 systemd 容器里核对 frp 配置），不会跳过 Python 静态单元策略断言。

```python
# frp_lab_tool.py 第 10/11 段：官方 frps verify、frpc verify 与 systemd-analyze verify 封装

def run_subprocess(cmd: List[str], env: Dict[str, str], secrets: Tuple[str, ...],
                   logger: JsonlLogger, label: str) -> None:
    """执行单个子进程（shell=False、stdin 关闭、20 秒超时）；非零退出抛受控 CardError。

    超时抛 E_TIMEOUT(2)；PermissionError 或输出含 permission denied 归 E_PERM(4)；
    其他非零退出归 E_VERIFY(3)。错误详情先脱敏再截断到尾部 200 字符。
    """
    started = time.monotonic()
    try:
        # 直接传参数列表给 subprocess.run，绝不经过 shell，避免通配或命令替换注入。
        proc = subprocess.run(
            cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace',
            timeout=20, check=False)
    except subprocess.TimeoutExpired:
        raise CardError(2, 'E_TIMEOUT', label + ' exceeded 20 second guard')
    except PermissionError:
        raise CardError(4, 'E_PERM', label + ' execution permission denied')
    except OSError:
        raise CardError(2, 'E_INTERNAL', label + ' could not be started')
    duration_ms = int((time.monotonic() - started) * 1000)
    combined = (proc.stdout or '') + '\n' + (proc.stderr or '')
    # DEBUG 事件只记结果与耗时；原始返回码放文本说明而不直接塞进限制 0-4 的 rc 字段。
    logger.emit('DEBUG', 'verify.exec', rc=0 if proc.returncode == 0 else 3,
                msg='%s finished status=%d' % (label, proc.returncode),
                bytes_=len(combined.encode('utf-8', errors='replace')), duration_ms=duration_ms)
    if proc.returncode != 0:
        tail = scrub(combined.strip(), secrets, 200)[-200:]
        if 'permission denied' in combined.lower():
            raise CardError(4, 'E_PERM', label + ' failed: permission denied; ' + tail)
        raise CardError(3, 'E_VERIFY', '%s failed (exit status %d): %s' % (label, proc.returncode, tail))


def resolve_frp_binary(bin_dir: str, name: str) -> str:
    """在指定 bin_dir 中定位 frps 或 frpc 可执行文件；不存在或不可执行抛 CardError(1, E_NOT_FOUND)。"""
    candidate = Path(bin_dir) / name
    if not candidate.is_file():
        raise CardError(1, 'E_NOT_FOUND', name + ' binary not found in --bin-dir')
    if os.name == 'posix' and not os.access(str(candidate), os.X_OK):
        raise CardError(1, 'E_NOT_FOUND', name + ' binary is not executable')
    return str(candidate)


def run_official_verify(stage_dir: str, bin_dir: str, skip_systemd: bool,
                        logger: JsonlLogger) -> Dict[str, int]:
    """对已渲染暂存目录依次做静态断言、frps/frpc verify 与可选的 systemd-analyze verify。

    返回 {'official': 通过命令数, 'toml_files': 2}；任何一步失败抛 CardError，由 main 映射退出码。
    注意：官方 verify 只校验配置，不登录 frps、不比对远端 token、不连接 localPort。
    """
    stage = Path(stage_dir)
    if not stage.is_dir():
        raise CardError(1, 'E_ARG', '--verify-dir is not an existing directory')
    files, env_texts = read_stage_bundle(str(stage))
    # 先用阶段目录内的真实配置文本与 env 文本做自洽断言（expected=None），不受当前 shell 默认端口影响。
    check_rendered_set(files, env_texts, expected=None)
    # read_env_file 同时核对 0600 权限位；权限过宽直接拒绝，不把秘密读进子进程环境。
    frps_env = read_env_file(stage / 'frps.env')
    frpc_env = read_env_file(stage / 'frpc.env')
    secrets = tuple(v for v in (frps_env.get('FRP_TOKEN', ''),
                                frps_env.get('FRP_DASH_PASSWORD', ''),
                                frpc_env.get('FRP_TOKEN', '')) if v)
    # 子进程环境以当前环境为底叠加对应 env 文件值；只传给子进程对象，不改本进程 os.environ。
    env_s = dict(os.environ)
    env_s.update(frps_env)
    env_c = dict(os.environ)
    env_c.update(frpc_env)
    frps_bin = resolve_frp_binary(bin_dir, 'frps')
    frpc_bin = resolve_frp_binary(bin_dir, 'frpc')
    # 官方子命令固定为 verify -c <渲染后配置文件>；路径为暂存绝对路径，避免 cwd 歧义。
    run_subprocess([frps_bin, 'verify', '-c', str((stage / 'frps.toml').resolve())],
                   env_s, secrets, logger, 'frps verify')
    run_subprocess([frpc_bin, 'verify', '-c', str((stage / 'frpc.toml').resolve())],
                   env_c, secrets, logger, 'frpc verify')
    checks = 2
    if not skip_systemd:
        # systemd-analyze verify 接收渲染后的单元路径；暂存验证时若报 /etc/frp/*.env 或二进制缺失，
        # 表示绝对路径尚未安装到位，应先按部署节安装或明确选择 --skip-systemd 只做部分核对。
        sysd = shutil.which('systemd-analyze') or '/usr/bin/systemd-analyze'
        if not Path(sysd).is_file():
            raise CardError(1, 'E_NOT_FOUND', 'systemd-analyze not found (use --skip-systemd for partial check)')
        run_subprocess([sysd, 'verify', str((stage / 'frps.service').resolve()),
                        str((stage / 'frpc.service').resolve())],
                       dict(os.environ), secrets, logger, 'systemd-analyze verify')
        checks += 1
    logger.emit('INFO', 'verify.ok', rc=0,
                msg='official verify commands passed', bytes_=checks)
    return {'official': checks}
```
条件：见卡头前提；`frps`/`frpc` 必须是 frp 0.65+ 且支持 `verify` 子命令（运行前可用 `frps verify -h` 核对子命令存在）；`frps verify` 与 `frpc verify` 的 Go 模板环境分别来自 `frps.env` 与 `frpc.env`，因此两端令牌若不同会先被静态检查拦下。
检测/噪声：辅助工具通过 fork/exec 启动 `frps`、`frpc`、`systemd-analyze` 子进程，auditd `execve` 记录到 `verify`、`-c` 与文件路径（命令行不含 token）；`frps verify`/`frpc verify` 是离线配置检查，不建立到 frps 控制端口的登录连接。

### 15. `frp_lab_tool.py` 第 11/11 段：模式分发、统一退出码与程序入口

本段实现 `main`：合并与校验配置、创建日志器并登记秘密脱敏、强制 `--selftest`/`--render`/`--verify-dir` 三选一、分发到对应函数，并把 `CardError` 和未预期异常统一转成 D02 退出码与 `fatal` JSONL。仅作为脚本直接执行时进入 `main`，被其他脚本导入时无副作用。

```python
# frp_lab_tool.py 第 11/11 段：模式分发、统一退出码与程序入口

def main(argv: List[str]) -> int:
    """程序入口：完成四层配置、日志初始化、三选一模式执行与统一异常映射；返回 0-4。

    --help 由 argparse 触发 SystemExit(0) 直接退出；其他异常均落为 0-4 退出码之一。
    """
    logger: Optional[JsonlLogger] = None
    known_secrets: List[str] = []
    try:
        # merge_config 内部处理 --help、JSON 层与 CSKF_* 环境变量层及非凭据命令行层。
        merged, unknown, args = merge_config(argv)
        # 提前收集秘密字符串供极端错误分支脱敏；validate_config 失败时也已能遮蔽其值。
        for key in ('frp_token', 'frp_dash_password'):
            raw_secret = merged.get(key)
            if isinstance(raw_secret, str) and raw_secret:
                known_secrets.append(raw_secret)
        # 只有 --render 要求外层提供真实非空凭据；--verify-dir 的凭据从阶段目录 0600 env 读取。
        cfg = validate_config(merged, require_secrets=bool(args.render))
        log_target = '-' if args.selftest else cfg['log_file']
        logger = JsonlLogger(log_target, cfg['log_level'])
        for secret in known_secrets:
            logger.add_secret(secret)
        # 三个运行模式互斥且必须恰好选一个，防止默认动作误写暂存目录。
        modes = int(bool(args.selftest)) + int(bool(args.render)) + int(bool(args.verify_dir))
        if modes != 1:
            raise CardError(1, 'E_ARG', 'choose exactly one of --selftest, --render, --verify-dir')
        # 未知 JSON 字段按 D02 只记一次 WARN 与数量，不打印字段名或字段值。
        if unknown:
            logger.emit('WARN', 'config.unknown_fields', rc=0,
                        msg='unknown JSON config fields ignored', bytes_=len(unknown))
        # config.loaded 只记模式与日志级别等安全元数据，不输出完整合并配置。
        logger.emit('INFO', 'config.loaded', rc=0,
                    msg='lab configuration validated mode=selftest:%d render:%d verify:%d'
                        % (int(bool(args.selftest)), int(bool(args.render)), int(bool(args.verify_dir))))
        if args.selftest:
            return run_selftest(args.template_dir, cfg, logger)
        if args.render:
            if not args.out_dir:
                raise CardError(1, 'E_ARG', '--render requires a non-empty --out-dir')
            # 先在内存完整渲染并通过 TOML/unit/秘密零落盘断言，再触碰输出目录。
            templates = load_templates(args.template_dir)
            files = render_templates(templates, cfg)
            env_texts = render_env_texts(cfg)
            check_rendered_set(files, env_texts, cfg)
            written = write_staging(args.out_dir, files, env_texts)
            total_bytes = sum(len(v.encode('utf-8')) for v in list(files.values()) + list(env_texts.values()))
            logger.emit('INFO', 'render.done', rc=0,
                        msg='staging files rendered; secrets kept in 0600 env files', bytes_=total_bytes)
            print('render ok: files=%d env_mode=0600' % len(written))
            return 0
        summary = run_official_verify(args.verify_dir, args.bin_dir, args.skip_systemd, logger)
        print('verify ok: official=%d' % summary['official'])
        return 0
    except CardError as exc:
        # 受控错误优先写进已打开的 logger；logger 尚未建成时直接写 stderr JSONL 兜底。
        detail = scrub(exc.detail, tuple(known_secrets), 220)
        err_text = '%s: %s' % (exc.short, detail)
        if logger is not None:
            logger.emit('ERROR', 'fatal', rc=exc.code, msg='lab tool aborted', err=err_text)
        else:
            write_stderr_jsonl('ERROR', 'fatal', exc.code, 'lab tool aborted',
                               err=err_text, secrets=tuple(known_secrets))
        return exc.code if 0 <= exc.code <= 4 else 2
    except Exception as exc:
        # 未预期异常只记录异常类名，不拼 str(exc)（其中可能含文件内容或秘密值）。
        err_text = 'E_INTERNAL: unexpected %s' % type(exc).__name__
        if logger is not None:
            logger.emit('ERROR', 'fatal', rc=2, msg='lab tool aborted', err=err_text)
        else:
            write_stderr_jsonl('ERROR', 'fatal', 2, 'lab tool aborted', err=err_text,
                               secrets=tuple(known_secrets))
        return 2
    finally:
        # 无论成功或异常，最后关闭本程序自己打开的日志文件句柄。
        if logger is not None:
            logger.close()


# 模块被导入时不执行配置读取或文件写入；直接运行时把 main 返回值交给操作系统退出码。
if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；命令行参数传参约定为 `main(sys.argv[1:])`（`argparse` 接收不含脚本名的列表）；同一进程内多次调用 `main` 时 `JsonlLogger` 每次自行关闭文件句柄，不污染调用方环境。
检测/噪声：`main` 是进程退出码的唯一出口；`SystemExit`（仅 `--help`）不被 `except Exception` 吞掉，非法参数走 `CardError(1, E_ARG)` 而非 Python 默认退出码 2。

## 预期行为与失败分支

从 `--render` 暂存目录部署到角色的标准路径时（以下命令在对应靶机以 root 执行；先记录目标文件是否已存在并备份到 0700 的 root 私有备份目录）：① 安装证书与私钥到 `/etc/frp/certs`（权限按前文表格，先建 `frp` 用户/组）；② 先对暂存目录运行 `python3 frp_lab_tool.py --verify-dir <本地暂存目录>` 通过静态与官方 verify；③ 服务端主机执行 `install -d -m 0755 /etc/frp`、`install -m 0640 -o root -g frp frps.toml /etc/frp/frps.toml`、`install -m 0600 -o root -g root frps.env /etc/frp/frps.env`、`install -m 0644 -o root -g root frps.service /etc/systemd/system/frps.service`，再 `systemctl daemon-reload`；④ 启动前先确认本机自建测试服务已在 `127.0.0.1:<LOCAL_PORT>` 监听（客户端主机侧），再 `systemctl start frps.service` 与 `systemctl start frpc.service`（分主机时各启各的）。`enable --now` 只在你明确要测试开机自启时执行，清理需对应 `disable`。手工直接运行 `frps verify -c frps.toml`/`frpc verify -c frpc.toml` 时，当前 shell 必须已导出同名环境变量（可用 wrapper `--verify-dir` 代替手工导出，避免令牌留在 shell history）。

| 情况 | 预期行为与可观察现象 | 辅助工具退出码 / 服务状态 | 短码 / 关键线索 |
| --- | --- | --- | --- |
| `--help` | 打印用法后退出 0，不读 JSON、不读模板、不写文件 | 0 | `E_OK`（无 JSONL 输出） |
| `--selftest`（默认空凭据） | 用内存合成凭据完成渲染、`tomllib` 解析、跨端一致性、单元策略与负向 env 检查；stdout 输出 `selftest ok: toml=2 units=2 env_files=2 synthetic_secrets=1 no_network=1` | 0 | `E_OK`（`selftest.ok` 写 stderr，不建 `<LOG_FILE>`） |
| `--selftest` 注入合法 `CSKF_FRP_TOKEN`/`CSKF_FRP_DASH_PASSWORD` | 用用户提供的测试凭据在内存验证，摘要中 `synthetic_secrets=0`；日志不含凭据原文 | 0 | `E_OK` |
| `--render` 成功 | 在 `--out-dir` 原子生成 6 个文件；`.env` 权限 0600，TOML/unit 在暂存目录为 0644；stdout `render ok: files=6 env_mode=0600` | 0 | `E_OK`（`render.done`）；暂存目录 `/etc` 根层会被拒绝 |
| `--verify-dir` 通过 | Python 静态断言 + `frps verify` + `frpc verify` +（未加 `--skip-systemd` 时）`systemd-analyze verify` 全部成功；输出 `verify ok` | 0 | `E_OK`（`verify.ok`）；**不**证明远端登录已成功 |
| 端到端正常链路（回环模式） | frpc 主动连 `127.0.0.1:<FRP_BIND_PORT>` 完成 TLS/mTLS 与 token 登录；frps journald 出现含 `client login`（如 `client login info`）与 `start proxy success` 的信息行；frpc journald 出现 `login to server success`、`proxy added: [<TUNNEL_NAME>]`、`start proxy success`；服务端 `ss -lntp` 见 `127.0.0.1:<REMOTE_PORT>` 与 `127.0.0.1:17500` | frps/frpc 持续运行（`Type=simple` 下 unit 为 active running） | `client login`、`start proxy success`、ESTABLISHED 长连接 |
| 回环管理面核对 | 在 frps 本机访问 `http://127.0.0.1:17500/api/serverinfo`（带 Basic Auth，用交互输入或受限凭据文件而非 argv 明文）返回 JSON 且 `clientCounts` 随在线客户端变化；未带凭据返回 401 | 管理 API 200 / 401；辅助工具不参与 | `webServer.addr` 只绑 `127.0.0.1`；外部网卡无法连接 17500 |
| 外部主机直接连 `<REMOTE_PORT>`（`proxyBindAddr=127.0.0.1` 未改） | 连接失败（超时或拒绝，取决于防火墙 drop/reject 策略），即便隧道已登录成功也如此；在 frps 本机用 `curl http://127.0.0.1:<REMOTE_PORT>/` 可验证转发 | frps/frpc 不退出 | 这是预期的回环绑定边界，不是 token 故障；若需跨机测远端口须另改 `proxyBindAddr` 并配防火墙源限制 |
| 两端 `<FRP_TOKEN>` 不一致、令牌错误或被吊销，且 `loginFailExit = false` | frps 拒绝登录；frpc **进程不退出**，unit 保持 active，journald 周期性出现登录失败（frp 原生 token 不匹配提示或等价的鉴权失败文本）并重试建连；`NRestarts` 不增长 | 无辅助工具退出码；frpc 进程退出码未产生 | `E_AUTH`（4）语义的运行态鉴权失败；出站呈重连脉冲而非持续长连接 |
| 对照实验把 `loginFailExit` 改回默认 `true` | 首次登录失败后 frpc 退出，systemd 按 `Restart=on-failure` 等待 `RestartSec=5` 秒后重新拉起，journald 出现 `Scheduled restart`/`restart counter`；持续失败最终触发 `StartLimitBurst=5` 进入 `failed` | 单元在 activating/auto-restart 与 failed 间变化 | systemd 重启计数与 5 秒周期；恢复后需 `systemctl reset-failed` |
| 服务端证书链/SAN 不匹配（frpc 不信 `<CA_PEM>` 或 SAN 不含连接 IP） | TLS 握手在证书校验阶段失败；frps 端记录握手错误，frpc 端记录证书验证错误（`x509`/`certificate`/`handshake` 子串，具体措辞随 Go 版本）并重试，代理不会启动 | 连接未建立；无 `start proxy success` | 离线先用 `openssl verify -CAfile <CA_PEM>` 与 `openssl x509 -ext subjectAltName` 定位 |
| mTLS 下客户端缺证书、证书过期或未由 `<CA_PEM>` 签发 | 若目标 0.65 配置已启用服务端客户端证书校验，握手被拒绝；frps 日志有 TLS handshake 失败原因，frpc 收 TLS alert 后重连；只有删掉客户端校验项才会退回单向 TLS 成功登录 | 代理不建立 | 用「换未授权测试 CA 签的客户端证书 → 必须失败」做双向认证反证，而非只看服务 active |
| `frps`/`frpc` 私钥权限为 `0600 root:root` | PID 1 能读 env，但降权后的 `frp` 用户打开私钥失败，进程启动即退出非零；systemd 每 5 秒重启直至触发 `StartLimitBurst` | unit `failed`；journald 有 `permission denied` 与退出状态 | 私钥改为 `0640 root:frp`；env 文件则保持 `0600 root:root` 不变 |
| 证书路径写到 `/root`、`/home` 或 `/tmp` 下 | 本卡 `validate_config` 直接拒绝；若绕过工具手写 TOML，则因 `ProtectHome=true`/`PrivateTmp=true` 在服务的挂载视图里文件不存在或不可见，启动报找不到文件 | 辅助工具退出 1（`E_ARG`）；手写配置运行时失败退出 | 把测试证书移到 `/etc/frp/certs` 并核对属主组 |
| `frps.env`/`frpc.env` 缺失或权限非 0600 | 缺失时因 `EnvironmentFile` 无 `-` 前缀，systemd 在 exec 前失败，服务不启动；非 0600 时 systemd 本身仍可能读取（systemd 不强制 0600），但本卡 `read_env_file` 拒绝并退出 3 | 单元启动失败 / 辅助工具退出 3 | 单元文件路径核对 `systemctl status`；权限 `chmod 600` 修复 |
| `{{ .Envs.FRP_TOKEN }}` 在手工 `verify` 时未注入环境 | frp 模板渲染得到空令牌或模板报错（视 frp 模板键策略与空值校验而定），`frps verify`/`frpc verify` 非零退出 | `frp verify` 原生非零（通常 1）；wrapper 映射 3 | 手工导出 `FRP_TOKEN` 或改用 wrapper `--verify-dir` 自动从 0600 env 注入 |
| `frps.toml` 或 `frpc.toml` 把根键写在 `[[proxies]]` 后 | frpc 代理元素多出未知键、根级缺键或类型冲突；`frpc verify` 非零退出；wrapper 的 `tomllib` 结构断言同样提前拦截 | wrapper 退出 3 | 检查文件物理顺序：所有点号根键在首个 `[[proxies]]` 之前 |
| `[[proxies]]` 混入 `[auth]`/`[transport]` 重复声明表 | 与前面的 `auth.method`/`transport.tls.*` 点号键冲突，TOML 解析报重复定义表 | wrapper 退出 3；官方 verify 非零 | 全程只用顶层点号键或只用表头，二选一不混写 |
| `<FRP_BIND_PORT>`、`<REMOTE_PORT>` 或 17500 已被占用 | `bind` 失败并输出 `address already in use`（或 EADDRINUSE 等价文本）；frps 进程退出，systemd 按 5 秒间隔重启直至触发限流 | frps 原生非零退出；unit 最终 `failed` | `ss -lntup` 查占用端口所属进程；换端口需两端 `bindPort`/`serverPort` 或 `remotePort` 同步改 |
| 防火墙拦截 `<FRP_BIND_PORT>`（drop 策略） | frpc TCP SYN 重传，日志报连接超时或拨号失败，隧道未建立但 frpc 进程仍运行；control 端口监听本身正常 | frpc 保持 active 运行 | 包级抓包见重复 SYN 无 SYN-ACK；对比防火墙规则与放行源地址 |
| `<LOCAL_PORT>` 在 frpc 本机未监听 | frpc 登录 frps 和注册代理均可成功，frps 侧也显示 `remotePort` 监听；但访问 `<REMOTE_PORT>` 时 frpc 回源连接 `127.0.0.1:<LOCAL_PORT>` 被拒，frpc 日志出现到本地端口的连接失败 | 隧道控制面正常，业务转发失败 | 先用本机 `ss -lntp` 和本机回环请求确认自建测试服务在 `127.0.0.1` 监听 |
| `ProtectSystem=strict` 下有人给 `log.to` 加了文件路径 | 服务尝试写 `/var/log/...` 或配置目录下的日志文件被只读挂载拒绝（`read-only file system` 或 `permission denied`） | 视 frp 日志打开时机可能退出或由 systemd 重启 | 去掉 `log.to` 文件路径，恢复 stdout 交 journald |
| systemd 版本不支持个别加固指令 | `systemd-analyze verify` 或启动日志给出未知指令告警；已支持的核心指令仍生效 | `systemd-analyze verify` 可能非零（wrapper 退出 3） | 用 `systemd-analyze --version` 核对版本并只删减非清单强制项，保留 `User`、`NoNewPrivileges`、`ProtectSystem` |

## 对应检测观测

以下观测按库内 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)（TLS/JA3/JA4 与非标端口盲区）、[JA3与JA4指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Linux持久化全景/检测映射.md](../../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md)、[Linux 审计日志](../../../../Linux/审计日志/README.md) 与 [systemd诊断](../../../../Linux/操作命令卡/systemd诊断.md) 整理。本卡证据状态为 `文档核对`，未在实机采集这些事件；字段名以目标发行版、Zeek/Suricata/auditd 版本与采集配置为准，专用规则名与阈值一律**写卡时回填**，不编造现成规则编号。

- **持久出站控制连接与进程/UID 关联（核心网络面）**：frpc 在客户端侧主动建立到 `<FRP_SERVER>:<FRP_BIND_PORT>`（默认 `17000`）的 TCP 长连接，由 `frpc` 进程、`User=frp`（非 root UID）发起。端点用 `ss -antp`（配合 `systemctl status frpc.service` 或 `/proc` 归属）确认连接属于哪个进程，服务端用 `ss -lntp` 确认 frps 监听 `<FRP_BIND_PORT>` 并看到对端 ESTAB。流量侧用防火墙连接跟踪、`conntrack`、Zeek `conn.log`（`id.orig_h`、`id.resp_h`、`id.resp_p`、`duration`、`orig_bytes`、`resp_bytes`）观察持续时间长、周期保持活跃（隧道有心跳/复用数据时字节数持续增长）的连接。单主机纯回环实验的流量只经过 `lo` 接口：外部网络探针、交换机镜像口和仅监听 `FORWARD` 链的规则都看不到，必须在端点 `lo` 上抓包或靠端点遥测。Linux 默认没有 Sysmon（Windows 的事件号 1/3 不可直接套用）；若部署了 Sysmon for Linux 才对应 Event ID 1（ProcessCreate）与 3（NetworkConnect，注意回环过滤配置）。连接发起无 DNS 查询（`serverAddr` 是 IP 字面量）时，`dns.log` 为空属预期而非异常。
- **frps/frpc 原生日志与 journald 字段（最直接证据）**：两个单元都设了 `StandardOutput=journal`、`StandardError=journal` 与 `SyslogIdentifier=`，journald 可按 `_SYSTEMD_UNIT=frps.service`/`frpc.service`、`_COMM=frps`/`frpc` 或 `SYSLOG_IDENTIFIER=frps`/`frpc` 过滤，导出用 `journalctl -u frps.service -u frpc.service -o json --no-pager`（字段含 `MESSAGE`、`__REALTIME_TIMESTAMP`、`_SYSTEMD_UNIT`、`SYSLOG_IDENTIFIER`、`_UID`；详见 [日志与内核消息](../../../../Linux/操作命令卡/日志与内核消息.md)）。本卡 TOML 设 `log.level = "info"` 与 `log.disableLogColor = true` 以保留信息行并去掉 ANSI 转义；检索关键字（匹配子串而非整行正则锚定，前缀时间戳/级别/源码文件行号随构建变化）：
  - frps 侧：`client login`（上游登录日志常见为 `client login info: ...`，含客户端 IP、frp 版本、系统/架构字段）、`start proxy success`（代理注册成功；不同版本落点可能分别在 frps 或 frpc 日志打出同名短语，两端 journal 一起检索）、代理名 `<TUNNEL_NAME>`、`start proxy failed` 或 `proxy` 监听冲突提示。
  - frpc 侧（其中 `login to server success` 与 `proxy added: [...]` 见库内 [frp与gost.md](../../../../身份权限/凭据获取与身份攻击/命令卡/补充工具/frp与gost.md) 的实测整理）：`login to server success`、`proxy added: [<TUNNEL_NAME>]`、`start proxy success`；失败侧检索 `login to server failed`（或 `login` + `failed`）、`token`（token 不匹配提示）、`tls`/`x509`/`handshake`/`certificate` 错误关键字。
  - 日志噪声与误报：健康检查、端口扫描与正常运维端口转发也会产生 `bind`/`accept`/连接错误；frps 的 `start proxy success` 只能说明代理注册成功，不证明业务对端 `<LOCAL_PORT>` 健康。日志可能被轮转、清理或改级别（`log.level = "error"` 会静默掉 info 行），因此必须与 `ss`、systemd 状态和流量侧交叉验证。另外，不要把辅助工具自产的 `frpconf` JSONL 与 frp 原生文本 `MESSAGE` 混为同一日志源。
- **远程监听端口与回环管理面观测**：在 frps 主机执行 `ss -lntup` 应看到 `frps` 进程监听 `<FRP_BIND_PORT>`、`127.0.0.1:<REMOTE_PORT>`（`<REMOTE_PORT>` 默认 `18080`）与 `127.0.0.1:17500`；若发现 `0.0.0.0:<REMOTE_PORT>` 或管理面绑到非回环地址，说明有人改动过 `proxyBindAddr` 或 `webServer.addr`，属于暴露面扩大告警点。管理 API 在 `lo` 上走明文 HTTP：本机 `tcpdump -i lo` 能看到请求路径（如 `/api/serverinfo`、`/api/proxy/tcp`）与响应 JSON 中的 `clientCounts`、代理名与端口映射，能看到 Basic Auth 头本身也是不应在非回环暴露管理面的理由。非标准端口上的 TLS 在 Zeek 中可能不会被自动识别为 `ssl` 服务：本地检测映射明确列出「非标端口 TLS 看不到 `ssl.log`」的盲区，排查时结合 `conn.log` 与端口配置，而不是只查 `ssl.log`。
- **mTLS 与证书观测（离线可证，线上可见性受 TLS 版本与 frp 首字节影响）**：
  - 端点与离线核对：`openssl verify -CAfile <CA_PEM> -purpose sslserver <FRPS_CERT>`、`openssl verify -CAfile <CA_PEM> -purpose sslclient <FRPC_CERT>`，以及 `openssl x509 -noout -subject -issuer -serial -dates -fingerprint -sha256 -ext subjectAltName,extendedKeyUsage` 核对签发者是否为测试 CA、SAN 是否含 `IP:127.0.0.1`、EKU 是否分别为 `serverAuth`/`clientAuth`。部署目录内文件哈希基线可发现证书被替换或私钥权限放宽。私钥内容绝不进日志、抓包附件或证据包。
  - 握手反证比肉眼找证书更可靠：mTLS 是否真正生效，用两组对照测试证明——把 frpc `certFile`/`keyFile` 换成另一张测试 CA 签发的客户端证书（或删掉这两行），预期握手失败且**不出现** `client login`/`start proxy success`；换回正确客户端证书后恢复。单靠「配置里写了 `trustedCaFile`」或「服务 active」不能证明双向认证开启。
  - 被动抓包限制：frp 0.65 基于 Go `crypto/tls`，协商 TLS 1.3 时服务端 `Certificate` 与客户端 `Certificate` 消息在握手加密段内，**被动抓包器/Zeek 看不到明文证书主体、颁发者与指纹**（TLS 1.2 才能在握手明文段直接看到证书与 `CertificateRequest`）。此外 frp 默认在 TLS 记录前带自定义首字节标识（`transport.tls.disableCustomTLSFirstByte` 默认 `false`），首字节不符合标准 TLS record type 时 Wireshark/Zeek/Suricata 可能直接不把它当 TLS 会话解析，连 JA3/JA4 都不产出。因此在 frp 默认配置下「看不到证书」「没有 `ssl.log`」不能推断没有 mTLS 或没有 TLS。若做对照实验把客户端/服务端 `transport.tls.disableCustomTLSFirstByte = true`（仅隔离靶场测试项，本卡模板默认不开启），传感器更容易按标准 TLS 解析并看到 JA3/JA4，具体是否改变线上行为须以该版本实测为准。也不要用 `openssl s_client -connect 127.0.0.1:<FRP_BIND_PORT>` 当健康探针（[TLS握手](../../../协议命令卡/TLS握手.md) 中的裸 TLS 探测不适用于带 frp 协议前缀/自定义首字节且期望 frp login 的控制端口，失败或超时不代表 frps 异常）。可用本地证书链检查与 frp 自身日志代替。
- **JA3/JA4 与非常规端口流量特征**：在客户端能解析出标准 ClientHello 的前提下（例如对照开启 `disableCustomTLSFirstByte`），frpc 使用 Go `crypto/tls`：JA3 五段（SSLVersion、十进制原序 Cipher 列表、扩展、椭圆曲线、点格式，去 GREASE）与 JA4 a/b/c 段反映的是 **Go TLS 栈参数组合**，与许多其他 Go 编写工具共享，不是 frp 专属指纹（JA4 拼接细节见库内注释文档）。`serverAddr` 为 IP 字面量时默认不带域名 SNI，JA4 a 段会出现无 SNI 的 `i` 标志；ALPN 也可能为空或与浏览器不同。Suricata `eve.json` 的 `tls.ja3.hash`/`tls.ja3s.hash`（开启 JA3 输出时）或 Zeek `ssl.log` 插件字段只能做基线偏离线索：把该主机罕见 JA3/JA4、无 SNI 或未知 SNI、非标准目的端口 `<FRP_BIND_PORT>`、长连接持续时间与高会话时长/固定重连间隔组合打分。JA4+ 不同子字段落点与许可证边界见 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 第 2.3、3.4 节；Suricata 是否内置 `ja4` 字段取决于版本，写规则前查本地版本输出字段。
- **systemd 启停/重启与进程观测**：journald 中 systemd（PID 1）对本单元的 `Starting`/`Started`/`Stopping`/`Stopped` 消息给出启停时间线；异常退出出现 `Main process exited`、`Failed with result`（部分版本）与 `Scheduled restart job, restart counter is at ...`，触发限流时出现 `Start request repeated too quickly` 并把 unit 置为 `failed`。用 `systemctl show frps.service -p ActiveState -p SubState -p NRestarts -p ExecMainStatus -p User -p Restart`（`NRestarts` 等属性名按本地 `systemd --version` 支持核对）做状态快照。注意 `Type=simple` 在 fork/exec 后即报 `Started`，token 错误或私钥不可读导致的稍后退出会紧跟在 `Started` 之后，不能只凭 `Started` 判定服务健康。进程级用 `ps -eo user,group,pid,comm,args`（规则里只取 `user`、`comm`、`args` 结构字段）观察非 root `frp` 用户运行 `frps`/`frpc`；`ExecStart` 无 token，若发现命令行带明文令牌或配置位于可疑临时目录属于偏离本卡基线的信号。auditd `execve`（`type=EXECVE` 的 `argc`/`a0..an`、`type=SYSCALL` 的 `exe`/`comm`/`auid`/`ses`）记录到 `frps`/`frpc` 启动和 `verify` 调用；父进程为 `systemd` 与手工交互 shell 启动的语义不同。
- **单元与配置文件写入审计（持久化/服务封装面）**：在靶场加载审计规则示例：对 `/etc/systemd/system` 加目录写/属性监控 `auditctl -w /etc/systemd/system -p wa -k systemd_unit_change`，对 `/etc/frp` 与 `/etc/frp/certs` **分别**加 `-w` watch（`-w` 只覆盖该目录本身及其直接条目变化，不递归覆盖下一级子目录）加 `-p wa -k frp_lab_config`。审计事件在 `audit.log` 中把同 `audit id` 的 `SYSCALL`（`syscall`、`exe`、`comm`、`auid`）、`PATH`（`name`、`nametype`、`mode`）与 `EXECVE` 关联：可看到单元文件或 `.wants/` 符号链接被创建（`systemctl enable` 建的软链）、`frps.env` 被写入（关注 `mode` 权限位是否为 0600）以及 `systemctl daemon-reload`/`enable`/`start` 命令序列。审计前提：`auditd` 正在运行、规则在测试前已加载（`auditctl -l` 核对）、写文件用的工具/编辑器有记录（`mv`/`rename` 新建替换也要看 `nametype`）。未开 auditd 的主机可退而用文件完整性监控（FIM）对比哈希与权限快照，但只能得到结果差异而非操作者 `auid`。库内对应 T1543.002 分析见 [Linux-cron与systemd服务-T1053.003-T1543.002](../../../../检测响应/持久化与启动链/Linux-cron与systemd服务-T1053.003-T1543.002.md) 与 [Linux持久化全景/检测映射.md](../../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md)。
- **防火墙边界与流量阻断证据**：本卡回环模式下 `proxyBindAddr`/`webServer.addr` 已限回环；若给 frps 控制端口加了专用 nftables 表限制来源，数据包侧可用 `nft monitor trace`（短时定向跟踪，需 root 且产生大量内核跟踪输出，仅限靶场）或计数器（`nft list table inet cskf_frp_lab` 查看规则 `counter` 命中包/字节数）确认拦截规则命中的是未授权源，而不是隧道自身故障。frpc 到 `<FRP_BIND_PORT>` 在放行名单内的主机应表现为一次或少量长连接；不在放行名单内的源表现为反复 SYN 重传（drop）或大量短连接 RST（reject），可作为边界策略有效性验证证据。远端 `<REMOTE_PORT>` 若保持 `127.0.0.1` 绑定，测试「外部无法访问、本机回环可转发」两联断言即验证边界生效，无需放开公网。

ATT&CK 回填（名称与编号仅作出处标注，战术归属以官方页面为准）：

| 编号与名称 | 本卡对应点 | 适用条件与误报/误用边界 |
| --- | --- | --- |
| [T1090.002 Proxy: External Proxy](https://attack.mitre.org/techniques/T1090/002/)（Command and Control） | 流量经外部/独立代理服务节点 `frps` 中继到内部回环服务，frpc 主动外连代理控制端口建立转发通道 | 本卡场景最贴切的隧道代理映射；但在纯回环单机实验里没有外部代理节点，网络跳数为零，只能按「代理转发机制」教学归类；反向代理、CDN 转发、企业正向代理也是常见正常业务，需结合资产白名单与 `<REMOTE_PORT>` 映射关系 |
| [T1573.002 Encrypted Channel: Asymmetric Cryptography](https://attack.mitre.org/techniques/T1573/002/)（Command and Control） | `transport.tls.force = true` 强制 TLS，使用非对称证书/密钥完成握手与密钥协商，mTLS 下双方证书参与认证 | TLS 本身广泛用于正常 HTTPS，单看「用了加密/TLS」不构成恶意或违规结论；mTLS 自签/私有测试 CA 证书、客户端持有固定客户端证书与配置目录中的 frp 项组合才有区分度 |
| [T1572 Protocol Tunneling](https://attack.mitre.org/techniques/T1572/)（补充对照） | 把本地 `<LOCAL_PORT>` 的 TCP 应用流量封装进 frp 控制/数据连接隧道传输 | 交接行 R-C2X-103 指定回填 T1090.002 与 T1573.002；T1572 作为同组隧道卡对照参考，不替代指定两项 |
| [T1543.002 Create or Modify System Process: Systemd Service](https://attack.mitre.org/techniques/T1543/002/)（Persistence / Privilege Escalation） | 写入 `/etc/systemd/system/frps.service`/`frpc.service` 并 `enable` 实现由 systemd 拉起的持久运行（本卡服务以非 root `frp` 运行，提权面已被降权限制） | 服务封装在本卡是运行方式与审计观测点；正常软件包安装也常创建 systemd 单元，须看写入主体、签名包管理器来源与命令行指向的 `/etc/frp` 配置 |

## 清理与回滚

以下清理只针对本卡自建实验对象；命令里不要写通配删除目录或 `iptables -F`，也不要批量 `pkill -f frp`/`killall frp` 误停同机其他合法 frp 服务。

- **停止与禁用实验单元（在哪台装了就在哪台停）**：先 `systemctl cat frps.service`（或 `frpc.service`）核对 `ExecStart` 确为 `/usr/local/bin/frps -c /etc/frp/frps.toml` 或本卡客户端路径，再执行 `systemctl disable --now frps.service`（客户端主机对应 `frpc.service`）；若单元处于 `failed`，追加 `systemctl reset-failed frps.service`（或对应客户端单元）。`disable` 会删除 `/etc/systemd/system/multi-user.target.wants/` 下对应软链接，`--now` 同时停止进程。只用 `systemctl` 回收控制组，不直接手工 `kill -9`（强杀后再启动会干扰 `Restart` 计数基线；确实卡死未退出时 systemd 已在 `TimeoutStopSec=15` 后处理）。
- **恢复原状与删除单元文件**：部署前若同名文件已存在，从部署前建立的 root 私有备份目录用 `cp -a`（或 `install -m` 按原属主权限）还原原 `frps.toml`/`frpc.toml`、原单元文件与原证书配置；若同名文件原本不存在，确认停止后删除本次安装的 `/etc/systemd/system/frps.service` 与（安装过的）`frpc.service`，以及本次写入 `/etc/frp/` 的 `frps.toml`、`frpc.toml`、`frps.env`、`frpc.env`。随后执行 `systemctl daemon-reload`。`systemd-analyze verify` 暂存验证若建过临时文件也一并清理。本卡不设置 `log.to` 文件，因此没有 frp 自产日志目录要删；只有辅助工具的 `cskf.jsonl`（若未用 `-`）需删除。
- **私钥、证书与 0600 env 清理顺序**：先删 0600 环境文件与私钥（`/etc/frp/frps.env`、`frpc.env` 以及仅属本实验的 `/etc/frp/certs/frps.key`、`frpc.key`、`frps.crt`、`frpc.crt`；CA 公钥证书 `/etc/frp/certs/ca.crt` 若目录下无其他实验使用再删，空目录用 `rmdir` 而非 `rm -rf` 清理，避免误删他人证书）。本卡全程没有把测试 CA 导入系统信任库（未写 `/usr/local/share/ca-certificates`、未跑 `update-ca-certificates`），因此不需要动系统信任锚；若你在额外测试中手工导入过系统信任库，撤销导入后重跑发行版对应 `update-ca-certificates` 并用 `ls /etc/ssl/certs` 或信任库查询确认移除。离线签发目录里的 `ca.key`（CA 私钥）、`*.csr`、`ca.srl`、签发副本证书也全部删除；测试令牌如曾在靶场之外复用，按泄露处理换用新令牌（靶场专用令牌直接废弃即可）。在固态硬盘/日志文件系统上 `rm` 不保证物理扇区擦除，因此根本原则是测试凭据从不用于靶场外。
- **`frp` 系统账号处理**：部署前先记录 `id frp` 是否已存在（建议写入部署记录备忘，不写入正式卡输出）。只有 `frp` 账号确由本次 `useradd` 新建、且 `ps -eo user,comm` 确认已无进程以该用户运行、`/etc/passwd` 家目录项为 `/nonexistent` 时，才执行 `userdel frp`（同名组无其他成员时 `groupdel frp`）；若账号是宿主机既有账号，**保留不删**，只撤销本卡单元与文件。
- **防火墙规则回滚**：若按本卡示例新建了专用表 `cskf_frp_lab`，用 `nft list table inet cskf_frp_lab` 核对内容后执行 `nft delete table inet cskf_frp_lab` 原子移除整张实验表；若是在既有链里临时加过规则，用与添加时完全对称的删除命令（如 `iptables -D INPUT ...` 或按 `nft` handle 删除单条规则）逐条撤销，**绝不执行 `iptables -F` 或清空既有 chain**。回滚后用 `nft list ruleset` 或 `iptables-save` 与实验前导出备份 diff，确认只剩原规则。
- **临时环境变量、配置与工具缓存清理**：在做过手工注入的 shell 中执行显式 `unset CSKF_CONFIG CSKF_FRP_SERVER CSKF_FRP_BIND_PORT CSKF_FRP_TOKEN CSKF_FRPS_CERT CSKF_FRPS_KEY CSKF_FRPC_CERT CSKF_FRPC_KEY CSKF_CA_PEM CSKF_TUNNEL_NAME CSKF_LOCAL_PORT CSKF_REMOTE_PORT CSKF_FRP_DASH_USER CSKF_FRP_DASH_PASSWORD CSKF_LOG_FILE CSKF_LOG_LEVEL FRP_TOKEN FRP_DASH_USER FRP_DASH_PASSWORD`（逐个列名，不用 `CSKF_*` 文件名通配）。删除实验用的 `cskf.json`（尤其填过 `frp_token` 副本的文件）、辅助工具 `cskf.jsonl`、模板/暂存目录副本、工具下载包与解压缓存、`python3 -m py_compile` 产生的 `__pycache__` 与 `frp_lab_tool.cpython-*.pyc`。frp 二进制若原本未安装且只为本实验放置到 `/usr/local/bin/frps`、`/usr/local/bin/frpc`，核对文件哈希确为本次放入的副本后再删除；若原机已有同名二进制或走包管理器安装，不删除既有文件。
- **回滚后复验清单**：
  - `systemctl is-active frps.service` 与 `frpc.service`（已删单元时返回 `inactive`/`unknown` 或非零）及 `systemctl is-enabled frps.service frpc.service` 不再显示 `enabled`；`systemctl list-unit-files | grep -E 'frps|frpc'` 无本次自建单元。
  - `test ! -e /etc/frp/frps.env`、`test ! -e /etc/frp/frpc.env` 以及已删除的 TOML/私钥路径均返回 0；`stat` 检查备份还原的原文件权限与 SHA-256 和实验前一致。
  - `ss -lntup | grep -E ':(17000|17500|18080)\b'`（把示例端口替换为本次实际 `<FRP_BIND_PORT>`、17500 与 `<REMOTE_PORT>`）无 `frps` 监听；客户端 `ss -antp` 无 `frpc` 到 `<FRP_SERVER>:<FRP_BIND_PORT>` 的残留连接。
  - 运行一次纯离线 `python3 frp_lab_tool.py --selftest --template-dir .` 仍返回 0（只证明模板工具正常，不证明系统无残留；系统无残留以上面 systemctl/ss/文件检查为准）。若系统曾被改到无法确定的状态，直接恢复隔离靶场虚拟机快照并核对快照哈希/网络隔离策略。

## 来源与许可

### 库内文件

- 规范与交接：[数据契约](../../../../../项目文档/数据契约.md)（「代码卡」卡头、分段、构建/校验与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与分段注释细则）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-103 需求行；本次按任务限制只写卡文件，未更新认领状态，未改目录 `README.md`）。
- frp 与隧道/TLS 对照：[frp与gost.md](../../../../身份权限/凭据获取与身份攻击/命令卡/补充工具/frp与gost.md)（库内已核对 frp 0.65.0 配置与 `login to server success`、`start proxy success`、token 不匹配提示；其证据状态为原卡的实测标签，本卡未照搬，本卡独立标 `文档核对`）、[CloudflareTunnel与访问策略](CloudflareTunnel与访问策略.md)（同目录多文件代码卡排版与离线自检组织参考）、[自签测试CA与校验](../transport/自签测试CA与校验.md)、[mTLS双向证书通道](../transport/mTLS双向证书通道.md)、[TLS指纹与ALPN_SNI配置](../transport/TLS指纹与ALPN_SNI配置.md)。
- 检测与审计资料：[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[JA3与JA4指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[TLS握手](../../../协议命令卡/TLS握手.md)、[Linux持久化全景/检测映射.md](../../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md)、[Linux-cron与systemd服务-T1053.003-T1543.002](../../../../检测响应/持久化与启动链/Linux-cron与systemd服务-T1053.003-T1543.002.md)、[Linux 审计日志 README](../../../../Linux/审计日志/README.md)、[systemd诊断](../../../../Linux/操作命令卡/systemd诊断.md)、[日志与内核消息](../../../../Linux/操作命令卡/日志与内核消息.md)、[只读视图与受管状态目录](<../../../../Linux/systemd服务/systemd 只读根视图下保留一个服务状态目录.md>)、[systemd 服务执行环境引用原文](../../../../参考资料/引用原文/systemd服务执行环境/原文正文.md) 与 [systemd.exec 来源说明](<../../../../参考资料/来源说明/systemd.exec 官方执行环境手册.md>)。

### 官方文档与上游出处（核对日期 2026-12-23，本卡未重新联网抓取）

| 来源 | 原始地址 | 版本与核对内容 | 许可与适用条件 |
| --- | --- | --- | --- |
| fatedier/frp 官方仓库与 v0.65.0 标签 | <https://github.com/fatedier/frp> ；<https://github.com/fatedier/frp/tree/v0.65.0> | frp 0.65+；TOML 配置结构（`conf/` 示例与 `docs/` 配置手册）、`verify` 子命令、Go 模板 `.Envs` 环境变量展开、TLS 配置项；本库未归档 frp 源码，精确字段与行为以目标 0.65+ 二进制 `frps verify`/`frpc verify` 实测复核 | Apache License 2.0；本卡未复制上游 Go 源码 |
| systemd.exec / systemd.service 手册 | <https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html> ；<https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html> | `EnvironmentFile=`（PID 1 读取、`KEY=VALUE`、`-` 可选前缀）、`User=`/`Group=`、`NoNewPrivileges=`、`ProtectSystem=strict`、`ProtectHome=`、`PrivateTmp=`、`CapabilityBoundingSet=`、`Restart=`/`RestartSec=` 语义；按本地库内 `systemd.exec` 核对记录转引 | 手册 XML SPDX 标识为 LGPL-2.1-or-later（据库内来源说明）；指令最低 systemd 版本随条目而异，本卡以 systemd 245+ 为教学基线 |
| OpenSSL 3.x 官方文档入口 | <https://www.openssl.org/docs/> | `req`（`-noenc`、`-addext`）、`x509 -req`（`-copy_extensions copy`、`-CAcreateserial`）、`verify -purpose`、`x509 -ext` | 文档与工具按 OpenSSL 3.x 许可（Apache-2.0）使用；仅用于自建测试 CA/证书 |
| Python 3 `tomllib` 文档 | <https://docs.python.org/3/library/tomllib.html> | Python 3.11+ 标准库 `tomllib.loads` TOML 1.0 解析与 `TOMLDecodeError` | PSF-2.0；本卡仅用标准库接口 |
| MITRE ATT&CK：T1090.002、T1573.002、T1572、T1543.002 | <https://attack.mitre.org/techniques/T1090/002/> ；<https://attack.mitre.org/techniques/T1573/002/> ；<https://attack.mitre.org/techniques/T1572/> ；<https://attack.mitre.org/techniques/T1543/002/> | External Proxy、Asymmetric Cryptography、Protocol Tunneling 与 Systemd Service 编号与名称对照 | © MITRE，CC BY-SA 4.0；编号与名称仅作出处标注与事实映射 |

### 许可

本卡文字、TOML/systemd 教学模板与 `frp_lab_tool.py` 辅助工具均为项目原创补写，采用 MIT 许可；未复制 frp 上游 Go 源码，frp 二进制与上游仓库按 Apache License 2.0 由原发布方授权。systemd 手册机制事实按对应 LGPL-2.1-or-later 文档说明转引，OpenSSL 与 Python 为标准工具/运行时引用，MITRE ATT&CK 编号与名称归 The MITRE Corporation 所有并按 CC BY-SA 4.0 标注。示例中的 `127.0.0.1`、端口 `17000`/`17500`/`18080`/`8080`、测试 CN（`cskf-frp-lab-ca`、`cskf-frp-lab-server`、`cskf-frp-lab-client`）、管理用户名 `cskf-viewer`、合成自检令牌与示意时间戳均为隔离靶场虚构值，不含真实域名、公网 IP、令牌、凭据或密钥。适用条件为 frp 0.65+、Linux systemd 245+、Python 3.11+（辅助工具）与 OpenSSL 3.x（证书签发），且只在已授权隔离靶场运行。

证据状态：**文档核对**（静态阅读库内文档与公开配置规范，未安装/运行 frp 0.65 或 systemd 单元，未采集实机事件与流量）。

取得日期：2026-12-23。
