# socat 转发与中继（R-TOOL-06）

- 服务：socat TCP/UDP 转发、TLS 包装、监听执行命令与文件读写 ｜ 端口：`<PORT>`（本地监听）、`<HOST>:<TARGET_PORT>`（转发目标） ｜ 动作：TCP/UDP 端口转发、TLS 终止/包装、客户端 TLS 校验与双向认证核对、IPv4/IPv6 地址族桥接、监听执行命令与写文件验证 ｜ 工具：`socat`、`curl` ｜ 适用系统与版本：Linux；socat 1.8.x（原 R-TOOL-06 实测与补写核对均为 Kali 包 1.8.1.3 / 1.8.1.3-2） ｜ 前提：授权范围内；两端可互通，`&` 启动的进程需记录 PID 以便结束；补写 TLS 单元中 `<CA>`、`<CERT>`、`<KEY>` 需指向预先准备好的 PEM 文件 ｜ 占位符：`<PORT>`、`<HOST>`、`<TARGET_PORT>`、`<CERT>`、`<KEY>`、`<FILE>`、`<PID>`、`<CA>` ｜ 证据状态：文档核对（R-KALI-139 补写；原 R-TOOL-06 段落保留原靶场实测）

## TCP / UDP 转发

`socat TCP-LISTEN:<PORT>,reuseaddr,fork TCP:<HOST>:<TARGET_PORT> &`
条件：需要把本地 `<PORT>` 的 TCP 连接转发到 `<HOST>:<TARGET_PORT>` 时使用；`&` 后台运行。
作用：`TCP-LISTEN` 监听、`reuseaddr` 允许地址复用、`fork` 为每个连接派生子进程以支持并发；后半段是目标地址。启动后用 `echo $!` 记 PID，结束时 `kill <PID>`。
`socat UDP-LISTEN:<PORT>,reuseaddr,fork UDP:<HOST>:<TARGET_PORT> &`
条件：需要 UDP 端口转发时使用。
作用：语法与 TCP 相同；目标端口无监听时日志报 `E read(...): Connection refused`，属目标侧未提供服务。

## TLS 包装

`socat OPENSSL-LISTEN:<PORT>,reuseaddr,fork,cert=<CERT>,key=<KEY>,verify=0 TCP:<HOST>:<TARGET_PORT> &`
条件：需要把明文 HTTP/TCP 后端包装为 TLS 服务时使用；`verify=0` 表示不要求客户端证书。
作用：`OPENSSL-LISTEN` 启用 TLS 监听、`cert=`/`key=` 指定服务端证书与私钥；`verify=0` 关闭对客户端的证书校验，缺少它时无客户端证书会报 `E SSL_accept(): error:...:SSL routines::peer did not return a certificate`。
`curl -sk -o /dev/null -w '%{http_code}\n' https://<HOST>:<PORT>/api`
条件：验证 TLS 包装后的服务是否可达时使用；`-k` 跳过服务端证书校验（自签场景）。
作用：`-s` 静默、`-o /dev/null` 丢弃正文、`-w '%{http_code}'` 只打印 HTTP 状态码。返回 `200` 说明 TLS 握手与转发成功；握手失败或证书不匹配得 `000`。

## 执行命令与写文件

`socat TCP-LISTEN:<PORT>,reuseaddr,fork EXEC:'/bin/sh',pty,stderr`
条件：需要让连接对端与交互式 shell 交互时使用（仅限授权靶场，属攻击性用法）。
作用：`EXEC:` 把程序绑定到连接的标准输入输出，`pty` 分配伪终端，`stderr` 把错误输出也送回连接；用 `/bin/sh` 连接后即为交互 shell。
`socat TCP-LISTEN:<PORT>,reuseaddr,fork EXEC:/bin/cat`
条件：只需要回显连接内容（功能验证）时使用。
作用：`EXEC:/bin/cat` 不加 pty，连接发送的数据被原样回显，便于确认转发链路无误。
`socat OPEN:<FILE>,creat,append -`
条件：需要验证以追加方式向文件写入数据时使用；`-` 表示标准输入/输出。
作用：`OPEN:` 打开文件，`creat` 不存在则创建，`append` 追加模式；常与监听端 `EXEC:` 组合或直接用管道喂数据验证写权限与内容。

## 预期输出与失败分支

- `E SSL_accept(): error:...:SSL routines::peer did not return a certificate`：服务端未设 `verify=0` 且客户端未提供证书；按场景补 `verify=0` 或配置客户端证书。
- 用 `curl --cacert` 访问自签或主机名不匹配的服务得 `000`：证书校验失败；可签发匹配 `<HOST>` 的证书，靶场验证用 `-k`。
- `E read(...): Connection refused`（UDP）：目标端口无监听，先确认目标服务。
- 交互 shell 连接后立即断开或没有回显：检查 PTY 与 `stderr` 选项；仅验证连通时改用 `/bin/cat`。
- 进程结束用 `kill <PID>`；`&` 启动时用 `echo $!` 记 PID，多个监听端口注意区分。
- 目标端口或监听端口被占：报 `bind ... Address already in use`，换端口并用 `ss -lntp` 核对。

## 对应检测观测

- 进程命令行含 `socat` 与 `LISTEN`、`OPENSSL-LISTEN`、`EXEC` 等在进程审计/EDR 中直接可见。
- TLS 包装会让抓包失去明文，需看证书主题、SNI 与连接时长；新出现的监听端口可由 `ss -lntp` 发现。

## 客户端 TLS、证书校验与地址族补写（R-KALI-139）

`socat TCP4-LISTEN:<PORT>,reuseaddr,fork TCP6:<HOST>:<TARGET_PORT>`
条件：需要把仅监听在 IPv4 地址上的入口流量桥接到仅走 IPv6 的后端服务时使用；本命令以前台方式运行（未加 `&`），需要后台运行时自行追加 `&` 并记录进程 PID。
作用：`TCP4-LISTEN` 在地址类型层固定协议族为 IPv4（源码 `xio-tcp.c` 的 `xioaddr_tcp4_listen` 为 `PF_INET`），`TCP6` 固定后端目标解析/连接为 IPv6（`xioaddr_tcp6_connect` 为 `PF_INET6`），因此能跨 IPv4 客户端到 IPv6 服务端做中继。`<HOST>` 若直接填 IPv6 字面量必须写成带方括号的形式（手册 `TYPE_IP_ADDRESS`/`TYPE_IPV6_ADDRESS` 明确规定 IPv6 十六进制地址放在方括号内，例如 `[2001:db8::1]`，不能裸写多冒号串），也可填只解析到 AAAA 的主机名。对比不带数字后缀的 `TCP-LISTEN`/`TCP`：源码 `xioaddr_tcp_connect` 与 `xioaddr_tcp_listen` 为 `PF_UNSPEC`，由解析结果、`pf` 选项与全局 IP 版本偏好决定——手册注明 **socat 自 1.8.0.1 起命令行 `-4` 为默认偏好**（`TCP-LISTEN` 默认监听 IPv4，除非给 `-6`、`pf=ip6` 或环境变量 `SOCAT_DEFAULT_LISTEN_IP`）。地址选项 `pf`（全名 `protocol-family`）可写数字或 `ip4`（值 2）、`ip6`（Linux 下值 10），会传入 `socket()` 和 `getaddrinfo()` 的 `ai_family`，并影响 `bind`/`range` 参数的地址写法。
`socat - OPENSSL:<HOST>:<TARGET_PORT>,min-proto-version=TLS1.2`
条件：需要通过 TLS 客户端连接目标服务、对端证书由系统默认 CA 信任且证书名称（SAN/CN）与 `<HOST>` 匹配时使用；左侧 `-` 表示标准输入/输出，适合前台交互测试 TLS 服务连通性。
作用：`OPENSSL` 是客户端 TLS 连接地址（手册主标签 `OPENSSL`（带主机与端口两个参数），交叉引用名 `OPENSSL-CONNECT`），**`verify` 默认值为 1**（`xio-openssl.c` 中 `opt_ver = true`，自 1.6.0 起默认开启）。未指定 `cafile`/`capath` 时源码调用 `SSL_CTX_set_default_verify_paths(ctx)` 加载系统默认信任根；默认 `verify=1` 会同时验证证书链签名、有效期与对端名称（客户端核对 `<HOST>`）。`min-proto-version`（手册亦列 `openssl-min-proto-version`，选项表另有 `min-version` 别名）指定允许协商的最低 SSL/TLS 版本（支持 `TLS1.2`、`TLS1.3` 等字面值），低于此版本握手被拒绝；对应上限参数为 `max-proto-version`。**不要在此写 `method=TLS1.2`**：`method=` 选项只有在 `./configure` 显式加 `--enable-openssl-method` 时才定义 `WITH_OPENSSL_METHOD` 编译进代码（`configure` 脚本默认分支结果为 `no`），Kali/Debian 包 `debian/rules` 只传了 `--disable-readline` 未开启它——在 Kali 二进制上传 `method=` 会因无法识别的地址选项而失败。
`socat - OPENSSL:<HOST>:<TARGET_PORT>,verify=1,cafile=<CA>`
条件：连接使用私有 CA 或实验台自签根证书签发的 TLS 服务，需要把信任锚限定为指定根证书 PEM 文件 `<CA>`（替代系统默认根）时使用；`<CA>` 必须是可读的 PEM 格式证书文件且路径不含未处理的英文逗号（英文逗号是 socat 选项分隔符）。
作用：`cafile` 指定信任的根证书 PEM 文件（`capath` 指定 OpenSSL 哈希证书目录）。源码 `_xioopen_openssl_prepare` 第 1391–1405 行中 `cafile`/`capath` 与系统默认信任路径是 **if/else 二选一分支**：只要传了 `cafile=<CA>` 就只调用 `SSL_CTX_load_verify_locations` 加载 `<CA>`，**不会叠加系统默认根**——私有 CA 签发的证书因此可被信任，其他公共 CA 证书在这条连接上反而不受信。`<CA>` 文件打不开或非合法 PEM 时 `SSL_CTX_load_verify_locations` 返回失败（源码返回 `STAT_RETRYLATER`，未设 `retry`/`forever` 参数时连接地址打开直接失败返回）。证书链通过后仍做名称匹配：客户端把 `<HOST>`（或被 `commonname=` 覆盖后的值）与证书 SAN 的 `GEN_DNS`（支持通配符）和 `GEN_IPADD`（IPv4 字符串比对、IPv6 二进制 `memcmp` 比对）匹配；若 SAN 无一命中，代码第 1957–1965 行**仍会回退检查证书主题 CN**（不同于浏览器“存在 SAN 即忽略 CN”的规则——自签证书没写 SAN 但 CN 匹配也能过）。另注意两点：① 源码在 `verify=1` 时明确打印 `OpenSSL: Warning: this implementation does not check CRLs`，socat **不检查 CRL 吊销列表**；② 仅链可信但名称不匹配会报 `certificate is valid but its commonName does not match hostname`（这条报错文案固定写 `commonName`，即便前面 SAN 也没匹配上也是这句），返回 `STAT_NORETRY` 不受 `retry` 重试挽救。
`socat - OPENSSL:<HOST>:<TARGET_PORT>,verify=1,cafile=<CA>,cert=<CERT>,key=<KEY>,commonname=example.test,snihost=example.test`
条件：目标 TLS 服务要求客户端证书（mTLS），或目标连接地址与证书上的 DNS 名不一致需要显式指定证书核对名与 SNI 名时使用；`<CERT>` 为客户端 PEM 证书（链），`<KEY>` 为对应私钥 PEM 文件，`example.test` 为示例保留域名（RFC 2606），实际按证书主题替换。
作用：客户端给出 `cert` 后源码先调 `SSL_CTX_use_certificate_chain_file` 加载证书链，再调 `SSL_CTX_use_PrivateKey_file` 读取私钥——私钥路径取 `opt_key ? opt_key : opt_cert`，所以若 `key=` 省略，socat 会尝试从 `<CERT>` 同一个 PEM 文件里读私钥（`cert` 手册亦允许证书与私钥合写同一 PEM 文件）；私钥与证书不匹配会在加载阶段报 `SSL_CTX_use_PrivateKey_file` 错误。`commonname=`（选项表别名 `cn`）在 `OPENSSL` 客户端上**同时覆盖证书名称核对目标与默认 SNI 主机名**（源码 282–295 行：`opt_commonname` 未给时先取 `hostname`，`snihost` 未给且 `opt_commonname` 不是 IP 字面量时 SNI 取 `opt_commonname`）；`snihost=` 单独修改 TLS 握手 SNI 扩展里发的名字。只改 `snihost` **不会改证书核对目标**（核对目标仍是 `<HOST>` 或 `commonname`）；若核对目标为 IP 字面量则不自动发 SNI 并打 `refusing to set empty SNI host name` 警告，若显式给 `snihost` 填 IP 字面量会打 `specified SNI host ... is an IP address` 警告；`no-sni=1`（别名 `nosni`）可关闭客户端 SNI。SNI 在 TLS 握手中是**明文传输**，抓包可直接看到。socat 客户端显式拒绝空的 `<HOST>` 参数（源码第 268–272 行报 `empty host name`），防止空字符串进入后续名称核对跳过逻辑。
`socat OPENSSL-LISTEN:<PORT>,cert=<CERT>,key=<KEY>,verify=1,cafile=<CA>,fork TCP:<HOST>:<TARGET_PORT>`
条件：需要搭建强制双向 TLS（mTLS）的 TLS 终止入口，要求每个接入客户端都必须出示由 `<CA>` 根签发的有效客户端证书后才转发到后端 `<HOST>:<TARGET_PORT>` 时使用；`<CERT>`/`<KEY>` 为服务端证书与私钥，前台运行便于观察握手错误。
作用：此候选写法与 `verify=0` 的普通 TLS 监听有本质区别：`verify=1`（也是默认）使源码第 1468–1471 行对上下文设置 `SSL_VERIFY_PEER | SSL_VERIFY_FAIL_IF_NO_PEER_CERT`——在服务端角色下 `SSL_VERIFY_FAIL_IF_NO_PEER_CERT` 强制要求对端出示证书，客户端无证书或证书非 `<CA>` 链会在 TLS 握手阶段直接失败（客户端常见对端报错即原卡实测见过的 `peer did not return a certificate` 类提示）。服务端校验客户端证书时信任锚限定在 `cafile=<CA>`（未给 `cafile`/`capath` 时回落系统默认 CA），**默认只查证书链/有效期、不核对客户端证书 CN 与客户端 IP/名字是否一致**（手册 646–648 行；只有显式加 `commonname=` 才在服务端开启对客户端证书 `commonname` 的核对，且该参数在 `verify` 未关闭时才有意义），同样**不查 CRL**。`fork` 对 `OPENSSL-LISTEN` 是**在 TLS 握手之前**派生子进程（手册 2993–2996 行；对比 `OPENSSL-CONNECT` 若在支持 fork 的场景是握手后 fork），单个客户端握手失败只影响子进程，父进程继续监听。注意此候选未写 `reuseaddr`：服务重启时若旧连接尚在 TIME_WAIT 可能报 `Address already in use`；后端 `TCP:` 未指定版本，受 IPv4 默认偏好/解析影响，跨地址族转发可显式写 `TCP4:` 或 `TCP6:`。另外若漏写 `cert=`（且非 `aNULL` 密码套件），源码先打 `no certificate given; consider option "cert"` 警告，握手会因无可用证书/密码套件失败。
`socat -4 -T 30 OPENSSL:<HOST>:<TARGET_PORT>,pf=ip4,verify=1,min-proto-version=TLS1.2,max-proto-version=TLS1.3`
条件：连接双栈域名时强制走 IPv4（避免目标 IPv6 不通导致 TLS 连接卡住），并希望空闲超过 30 秒的会话自动关闭退出时使用。
作用：`pf=ip4` 在地址选项级把 `getaddrinfo` 的协议族固定为 IPv4（`pf=ip6` 固定 IPv6）；与 `-4` 的区别是 `-4` 只在没有其他指定时设偏好（自 1.8.0.1 起默认就是 `-4`），`pf=ip4` 直接锁定 `ai_family`——同理不要在已写死协议族的 `TCP4:` 地址上再强加冲突的 `pf=ip6`。`max-proto-version=TLS1.3` 与 `min-proto-version=TLS1.2` 组合限定版本协商窗口（用于兼容性/降级测试；版本字符串不在合法词表内时 `_xio_openssl_parse_version` 返回错误并令准备阶段失败）。`-T 30` 是**总空闲超时**（进入数据传输循环后连续 30 秒无数据/无事件则终止，不是 TCP 建连超时；建连超时的地址选项是 `connect-timeout`）。特别注意 `-T` 参数自 **1.8.0.1 起语义变化**：`0` 不再表示“无限等待”而是 0 超时，**小于 0 的值（默认 `-1`）才表示无限**——从旧教程照搬 `-T 0` 会得到一空闲就退出的行为。手册规定因 EOF 或空闲超时正常终止时退出码为 `0`。

## 客户端 TLS 补写失败分支与判读（R-KALI-139）

- **退出码与重试语义**：手册 `socat.yo` 明确退出码规则为“EOF 或空闲超时正常结束给 `0`，错误给正值，致命错误（fatal）给负值”；shell 的 `$?` 只保留 8 位无符号值（0–255，负值退出码会被映射成 255 等非零整数），自动化脚本统一以 `rc != 0` 判失败再读 stderr。打开类错误中 `STAT_RETRYLATER`（例如证书链验证失败、CA 文件加载失败）只有在指定 `retry`/`forever` 时才重试，默认 `retry` 为 0 直接返回失败；`STAT_NORETRY`（如主机名/CN 不匹配）即便配了 `retry` 也不重试。`fork` 模式下握手错误由子进程打印，父进程退出码不反映后续每次客户端握手失败。
- **日志级别与排错开关**：默认只打印 fatal、error、warning 三级；加 `-d` 增加 `notice`（可看到 `peer certificate is trusted`、`trusting certificate, commonName matches`、`successfully connected to SSL server` 以及 `option openssl-verify disabled, no check of certificate` 等关键判读行）；`-d -d`（或 `-dd`）增加 info 级、`-d -d -d` 到 info、`-dddd` 到 debug。排 TLS 握手失败建议前台运行并加 `-d`，观察错误发生在 `SSL_CTX_load_verify_locations`（CA 文件本身有问题）、`SSL_connect`（握手协议/密码套件/版本协商失败）、证书链 `verify_result`（自签不受信或链不完整）还是最后的 `commonName does not match hostname`（名称核对失败）。
- **`verify=0` 的真实含义与安全边界**：源码在 `opt_ver == false` 时设置 `SSL_VERIFY_NONE`（`xio-openssl.c` 1476–1479 行），并在后续 `openssl_handle_peer_certificate` 中第 1852–1856 行**直接跳过名称核对返回成功**（若对端根本不给证书，也打 `no peer certificate and no check` 后放行）。所以原卡服务端 `verify=0` 确实让监听端不要求客户端证书，但对 `OPENSSL` 客户端而言 `verify=0` 意味着**既不验 CA 链也不验域名/有效期，完全失去防中间人能力**（手册原话警告会使加密形同虚设），仅限隔离靶场临时联通验证；需要访问自签服务时优先用 `cafile=<CA>` 而不是 `verify=0`。
- **地址族、IPv6 与协议类型边界**：`<HOST>` 位置为 IPv6 字面量时一律带方括号（如 `[::1]`）；`TCP4`/`TCP4-LISTEN` 只接受 IPv4、`TCP6`/`TCP6-LISTEN` 只接受 IPv6。`TCP6-LISTEN` 的 `ipv6only` 默认值**取决于操作系统**（手册 `ipv6only` 说明），在 Linux 双栈环境下若希望严格只接 IPv6 可显式加 `ipv6only=1`；写 `ipv6only=0` 时同端口还可能收到 IPv4 映射连接。`OPENSSL`/`OPENSSL-LISTEN` 基于 TCP 流（HTTP/SMTP 等上层协议透传），不能直接拿 `OPENSSL-DTLS-CLIENT`/`OPENSSL-DTLS-SERVER`（UDP 上的 DTLS，源码另有独立地址描述符与参数组）的选项混套到 UDP 地址上。
- **候选 3 的转发与守护注意**：`OPENSSL-LISTEN` 只是 TLS 解密后在右侧地址转发明文字节流，若后端 `<HOST>:<TARGET_PORT>` 本身也是 HTTPS 服务，右侧必须改用 `OPENSSL:<HOST>:<TARGET_PORT>,...` 做二次 TLS 客户端包装，否则把明文发给 HTTPS 端口会收到后端直接断开或 400 类响应。监听 `EXEC` 或转发类命令涉及开放端口访问权限，生产环境应配合 `range=`/`bind=` 限制来源并遵循原卡授权前提。

## 来源与许可

- socat 1.8.x（Gerhard Rieger），GPL-2.0；项目自行补写，MIT 许可。
- R-KALI-139 补写来源（取得 2026-12-29，静态核对未运行转发）：Kali 源包 `socat` `1.8.1.3-2`（`https://http.kali.org/kali/pool/main/s/socat/` 的 `socat_1.8.1.3-2.dsc`；上游 `socat_1.8.1.3.orig.tar.bz2` SHA-256 `25bc6476292b2e614220989c77b0b6fca87bb2525d9747b31a6639b1fb602418`，经 `deb.debian.org/debian/pool/main/s/socat/` 取得重算与 `.dsc` 一致）中的 `doc/socat.yo`（地址说明、`OPENSSL`/`OPENSSL-LISTEN`、OPENSSL 选项组、`pf`/`ipv6only`、`-4`/`-6`/`-0`、`-T`、`-d` 与退出码段）、`xio-openssl.c`（`opt_ver = true`、`cafile`/`capath` 与 `SSL_CTX_set_default_verify_paths` 分支、`SSL_VERIFY_PEER|SSL_VERIFY_FAIL_IF_NO_PEER_CERT` 与 `SSL_VERIFY_NONE`、SNI/commonname 设置、SAN GEN_DNS/GEN_IPADD 与 CN 回退核对、不检查 CRL 警告、`cert`/`key` 读取）、`xioopts.c`（`cn`/`min-version` 等别名）、`xio-tcp.c`（`PF_INET`/`PF_INET6`/`PF_UNSPEC`）；`socat_1.8.1.3-2.debian.tar.xz`（SHA-256 `8fbf9539d3f3916671e1ce6f7d9bfe0b488ecc5b4c40f8d24d6343e63db3c4e4`）中的 `debian/rules`（仅 `--disable-readline`）、上游 `configure`（`--enable-openssl-method` 默认 `no`）与 `debian/changelog`（上游 `1.8.1.1-1` 修复 CVE-2026-56123，包版本 `1.8.1.3-2`）。socat 许可 GPL-2.0，补写文字 MIT。
- 卡片只保留命令与判读，不含靶场输出记录。
