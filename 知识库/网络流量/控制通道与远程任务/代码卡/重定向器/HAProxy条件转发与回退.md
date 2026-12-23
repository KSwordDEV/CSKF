# HAProxy ACL（UA/路径/SNI 过滤）转发与回退配置（R-C2X-98）
语言/运行时：HAProxy 配置（`haproxy.cfg` 模板；配套 Python 3.11+ 渲染与自检脚本 `render_haproxy.py`） ｜ 平台与架构：Linux x86_64 / ARM64（隔离靶场虚拟机或容器；前台 `haproxy -db` 或 systemd 运行） ｜ 依赖与版本：HAProxy 2.8 LTS 或 3.0+（D02 第 8 节基线 2.8+，官方维护线含 2.8/3.2/3.4 LTS）、OpenSSL 3.x（HAProxy `ssl` 编译支持与 `openssl` 测试证书生成）、Python 3.11+（仅配置合并、模板渲染与调用 `haproxy -c` 的辅助脚本）、jq 1.7+（可选，校验 `cskf.json`） ｜ 前提与权限：仅自有域名与已授权隔离靶场；绑定 443 需 root 或 `CAP_NET_BIND_SERVICE`（回环实验可改 `127.0.0.1` 高端口）；测试证书 SAN 覆盖 `<ALLOWED_SNI>`，`<SITE_CERT>` 为含私钥的 PEM bundle 且权限 0600；`<DECOY_404>` 对 HAProxy 运行用户可读；`be_c2` 上游默认走明文 HTTP（`<C2_PORT>` 若为纯 HTTPS 服务需在 `server` 行加 `ssl`） ｜ 动作：`frontend fe_https` 执行 `bind *:443 ssl crt <SITE_CERT>`、`mode http`、`option httplog` 与四个 ACL（`ssl_fc_sni`、`hdr_sub(User-Agent)`、`path_beg`、`hdr(host)`），用 `use_backend be_c2 if ok_sni ok_ua ok_path ok_host` 放行到 `backend be_c2`（`server c2 <C2_HOST>:<C2_PORT> check`），其余经 `default_backend be_decoy` 由 `http-request return status 404 content-type text/html file <DECOY_404>` 本地回诱饵页；配 `timeout connect 3s`、`timeout server 30s`、`timeout client 60s`；`haproxy -c -f <HAPROXY_CFG>` 校验 ｜ 占位符：`<SITE_CERT>`、`<ALLOWED_SNI>`、`<ALLOWED_UA_TOKEN>`、`<URI_PREFIX>`、`<ALLOWED_HOST>`、`<C2_HOST>`、`<C2_PORT>`、`<DECOY_404>`、`<HAPROXY_CFG>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-98 的完整配置模板与离线渲染/自检工具：HAProxy 主配置模板保存为 `haproxy.cfg.in`，渲染后得到 `<HAPROXY_CFG>`（默认 `./haproxy.cfg`）；配套 Python 脚本保存为 `render_haproxy.py`（UTF-8 无 BOM）。它供防守方与学习者在**已授权隔离靶场**中复现并观察七层重定向器（redirector）的工作方式：HAProxy 在 443 端口终结 TLS，对同一条 HTTPS 入口连接按客户端 TLS SNI（`ssl_fc_sni`）、HTTP `User-Agent` 子串、请求路径前缀和可选的 HTTP `Host` 头做白名单判定；只有同时满足条件的请求才被反代到后端 `<C2_HOST>:<C2_PORT>`（靶场自建模拟服务或 D04 测试服务端），其余请求不接触任何后端服务器，由 HAProxy 本地直接返回固定 404 诱饵 HTML。通过对照 HAProxy 访问日志中的 SNI、Host、UA、路径、后端/服务器名与状态码，读者可以直观看到「放行只有上游 200、其余一律诱饵 404（或上游故障时的 502/503/504）」的边界，并识别健康检查频率、源 IP 收敛、证书与 TLS 指纹等防守观测点。

拓扑：`靶场客户端 curl/openssl → HAProxy fe_https（*:443，终止 TLS）→ 四项 ACL 同时命中：backend be_c2 → <C2_HOST>:<C2_PORT>（health check + 明文 HTTP 反代）；任一 ACL 未命中：default_backend be_decoy → 本地 http-request return 404（无上游连接）`。

边界：本卡只用于自有域名（示例统一用 RFC 2606 保留的 `.test` 后缀）、回环地址 `127.0.0.1`、RFC 1918 私网地址与自建测试证书，不写真实域名、公网 IP、真实令牌、凭据或密钥，也不针对第三方站点、CDN 或他人主机做探测。模板中的 `bind *:443` 监听所有本机 IPv4 接口，**只允许出现在有防火墙隔离、不与公网互通的靶场虚拟机/容器内**；单机回环实验或普通用户无 443 绑定权限时，可在渲染时传 `--listen-bind 127.0.0.1:8443`（或手工把渲染结果中的 `bind` 行改为 `bind 127.0.0.1:8443`），ACL 与回退语义完全不变。由于 HAProxy 在 `fe_https` 终止 TLS，它会接触请求头、路径与请求体的明文并持有 `<SITE_CERT>` 内的私钥，测试证书与私钥只在临时目录保存、权限 0600、实验后删除，不入库。本卡不展开针对真实系统的攻击步骤，不解析、不生成真实 C2 信封或载荷，仅转发 HTTP 字节流；协议信封与 API 语义分别见库内 [协议与帧格式约定](../协议与帧格式约定.md)（D03）与 [API 契约](../server/API契约.md)（D04）。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。重定向器职责对照与四层限速实现可参见库内姊妹配置卡 [重定向器过滤与转发（nginx/iptables）](../redirector/nginx与iptables规则.md)，Host/SNI 分离观测衔接 [域前置 Host 与 SNI 分离客户端](../transport/域前置Host与SNI分离.md) 与 [检测映射：C2 流量与协议特征](../../C2流量与协议特征/检测映射.md)。本卡为静态撰写与官方文档核对，**未在本机运行 `haproxy -c`、未绑定端口、未采集实机日志或抓包**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`mode http` 与 TLS 终结是七层 ACL 的前提**：`hdr_sub(User-Agent)`、`hdr(host)`、`path_beg` 都要求读取解密后的 HTTP 请求头/路径，因此 `fe_https` 必须同时有 `bind ... ssl crt <SITE_CERT>`（终结 TLS）与 `mode http`（HTTP 代理模式）；若误写 `mode tcp`，HTTP 层 ACL 取不到样本，命中结果与 `use_backend` 行为都会偏离预期。`<SITE_CERT>` 传给 `crt` 参数，HAProxy 要求该 PEM 文件同时含服务端证书（可带中间证书链）与对应私钥（常见做法是把 `cert.pem` 与 `key.pem` 顺序拼接为一个文件），并设置 `chmod 600`；证书 SAN 至少要包含 `<ALLOWED_SNI>`，否则客户端即使 TLS 连到 HAProxy 也会因主机名校验失败而断在握手阶段，根本走不到 UA/路径判定。测试证书生成命令（OpenSSL 3.x，靶场临时目录内执行）：`openssl req -x509 -newkey rsa:2048 -sha256 -days 30 -noenc -keyout key.pem -out cert.pem -subj "/CN=<ALLOWED_SNI>" -addext "subjectAltName=DNS:<ALLOWED_SNI>,DNS:<ALLOWED_HOST>" && cat cert.pem key.pem > site.pem && chmod 600 site.pem`（`<ALLOWED_SNI>` 与 `<ALLOWED_HOST>` 不同时把两个域名都放进 SAN，或按实际测试目标调整 SAN）。自签 CA/自有测试 CA 校验口径可参见 [自签测试 CA 与校验](../transport/自签测试CA与校验.md)。
2. **`acl ok_sni ssl_fc_sni -i <ALLOWED_SNI>` 匹配的是 ClientHello 的 SNI**：`ssl_fc_sni` 取前端 TLS 连接握手时客户端发来的 `server_name` 扩展；`-i` 表示字符串比较忽略大小写，未写 `-m` 时 `ssl_fc_sni` 默认按精确字符串（`str`）比较，不是子串或通配符匹配。两个直接后果：其一，SNI 必须是完整域名（`<ALLOWED_SNI>` 不要带端口或尾部 `.`，客户端发来的 SNI 不带端口，末尾点也会被判不等）；其二，客户端不发 SNI 时（如 `curl -k https://127.0.0.1/` 直接按 IP 访问、或 `openssl s_client -noservername`），`ssl_fc_sni` 为空，`ok_sni` 为假，请求落到 `be_decoy` 返回 404，并在自定义 `log-format` 的 `sni` 字段看到空值。`bind` 行未显式限制 `alpn` 时，若协商出 HTTP/2，`ssl_fc_sni` 在同一连接上固定不变，而 Host/UA/path 按每条请求单独判定。
3. **`acl ok_ua hdr_sub(User-Agent) -i <ALLOWED_UA_TOKEN>` 是「子串匹配」，不是正则也不是全等**：HAProxy 的 `hdr_sub(<头名>)` 是 ACL 专用的预绑定匹配方式取样本函数——圆括号里传的是**请求头名称** `User-Agent`，默认匹配方式（match method）是 `sub`（子串包含），等价于 `hdr(User-Agent)` 配合 `-m sub`，再叠加 `-i` 表示忽略 ASCII 大小写。这与 `hdr(User-Agent) -m reg ...`（正则匹配）和 `hdr(User-Agent) -i ...`（整串精确相等）都不同。靶场默认 token `CSKF-LabAgent/1.0` 只出现在自定义客户端 UA 中；若把 `<ALLOWED_UA_TOKEN>` 设成过短或过泛的字符串（如单个字母、纯数字），正常浏览器或扫描器 UA 也容易因子串巧合而命中 `ok_ua`，防守判读时不能仅凭「UA 命中白名单 token」就断定是同一客户端家族。另外，模板中 `<ALLOWED_UA_TOKEN>` 未加引号，为避免空格拆词把多个值变成 OR 关系、或以 `-` 开头被当成 ACL 标志（如 `-m`），`render_haproxy.py` 会拒绝含空白、引号或首字符为 `-` 的 token；手工改配置若确需带空格的 token，应给模式加双引号并复核 ACL 语义。
4. **`acl ok_path path_beg <URI_PREFIX>` 不带 `-i`（区分大小写）且只看路径不看查询串**：与 `ok_sni`/`ok_ua`/`ok_host` 不同，清单行的 `path_beg` 没有 `-i`，因此路径前缀比较**区分大小写**（`/API/V1/` 不会命中 `/api/v1/`）。`path` 取的是 URL 解码后的路径部分，**不含 `?` 后的查询串**，所以 `/api/v1/poll?task=1` 与 `/api/v1/poll` 在 `ok_path` 上结果一致；但 `%r` 或日志中的请求行会带查询串，若客户端把令牌放在 query 里，访问日志也会留下，生产审计应做脱敏。`path_beg` 是纯前缀匹配：`path_beg /api/v1` 会同时放行 `/api/v1`、`/api/v1/poll`，也会误放行 `/api/v10` 或 `/api/v1x`；因此本卡靶场默认 `<URI_PREFIX>` 取带尾斜杠的 `/api/v1/`，用尾斜杠做路径段边界（代价是裸 `/api/v1` 不带尾斜杠时不命中），渲染脚本遇到不带尾斜杠的前缀会打一条 `WARN` 日志提醒越界匹配风险。
5. **`ok_host`「可加」与 `use_backend ... if a b c d` 的全与（AND）语义**：`hdr(host)` 取 HTTP `Host` 头原值，`-i` 忽略大小写，默认精确匹配；若客户端显式发 `Host: edge.lab.test:443`，值里会带 `:443` 端口，导致不带端口的 `<ALLOWED_HOST>` 精确比较失败。更关键的是：HAProxy 里单独写一行 `acl ok_host ...` 而不在任何规则中引用它，对流量**没有任何影响**；一旦按清单行写 `use_backend be_c2 if ok_sni ok_ua ok_path ok_host`，`if` 后面的多个 ACL 名用空格分隔就是**逻辑与（AND）**，`ok_host` 立即变成必选项，只有四项同时满足才转发到 `be_c2`。若只想启用「三项 ACL（SNI+UA+路径）」、不强制 Host，应把 `use_backend` 行改为 `use_backend be_c2 if ok_sni ok_ua ok_path`（模板中保留清单行原样，替换写法在段 3 注释中给出）；若写成 `use_backend be_c2 if ok_sni ok_ua ok_path or ok_host`，`or` 的优先级语义会让 `ok_host` 单独成立就放行，属于常见配置事故。
6. **`use_backend` 逐条顺序匹配、`default_backend` 兜底与连接复用**：HAProxy 在 `mode http` 下按配置顺序评估 `use_backend`，第一条 `if` 条件成立的规则生效；没有任何 `use_backend` 命中时才走 `default_backend be_decoy`。因为 `be_decoy` 是兜底，它必须放在所有 `use_backend` 规则之后的语义位置（本卡只有一条 `use_backend`，无顺序歧义）。在 HTTP/1.1 keep-alive 或 HTTP/2 多路复用下，`use_backend` 是**按请求（request）**评估的，不是一条 TCP/TLS 连接选一次后端就固定到底：同一 TLS 连接上，第一个请求四项命中进 `be_c2` 并拿到 200，紧接着第二个请求改了路径或 UA，就会被分到 `be_decoy` 拿 404；因此 HAProxy 访问日志按请求逐行记录，不能把「同一源 IP/同一连接出现过一次 200」理解成「该连接后续全部放行」。
7. **`server c2 <C2_HOST>:<C2_PORT> check` 默认向上游说「明文 HTTP」且不传客户端真实源 IP**：客户端到 HAProxy 是 HTTPS，但 `server` 行未写 `ssl` 时，HAProxy 到 `<C2_HOST>:<C2_PORT>` 发送的是**明文 HTTP 请求**（保留原始路径与查询串，并默认加上 HAProxy 自身的连接管理行为；本卡未开 `option forwardfor`，不会自动追加 `X-Forwarded-For`，后端看到的 TCP 源地址恒为 HAProxy 所在主机地址）。如果 `<C2_PORT>` 实际是只讲 TLS 的 HTTPS 服务（例如 D04 示例的 8443 HTTPS 端口），把明文 HTTP 打过去会出现对端拒绝/重置或返回非预期响应，HAProxy 向客户端回 **502 Bad Gateway**（日志 `b=be_c2`、服务器为 `c2`），既不是上游 200 也不是诱饵 404；跨主机或跨网段时明文 HTTP 还意味着内网链路上可见明文载荷。隔离靶场若要让 `be_c2` 连本机明文 HTTP 模拟服务，把 `<C2_PORT>` 指向该模拟服务端口即可（如 `8080` 或 `8443` 上自建的明文 HTTP 测试端点）；若确需上游 HTTPS，应在 `server` 行增加 `ssl verify required ca-file <CA>`（模板注释里给出示例），并确认客户端到后端链路都受控。
8. **`check` 产生的上游健康检查流量与客户端 200/404 完全解耦**：`server ... check` 开启主动健康检查，未显式配置 `inter` 时默认检查间隔约为 1 秒量级（具体调度受 HAProxy 内部定时器与负载影响；可用 `inter`/`fall`/`rise`/`timeout check` 调整，但清单行保持精简写法）。健康检查默认是到 `<C2_HOST>:<C2_PORT>` 的 **TCP 连接探测（connect()）**，不带 HTTP UA 和路径，也不经过 `ok_sni`/`ok_ua`/`ok_path` ACL。这意味着：即使所有客户端探测都被 `be_decoy` 以 404 挡住、没有任何请求进入 `be_c2`，HAProxy 进程仍会按固定节奏向 `<C2_HOST>:<C2_PORT>` 发起短 TCP 连接；一旦检查失败累计到默认 `fall` 次数导致服务器标记为 DOWN，`ok_sni ok_ua ok_path ok_host` 全部命中的请求也会因 `be_c2` 无可用服务器而收到 **503 Service Unavailable**（后端为 `be_c2`、服务器常为 `<NOSRV>`），而**不会自动改走 `default_backend`**——`default_backend` 只在 ACL 路由阶段兜底，不负责后端故障时的二次回退。
9. **`backend be_decoy` 的 `http-request return ... file <DECOY_404>` 是本地短路应答**：`http-request return` 在 HAProxy 内部直接生成 HTTP 响应，不连接任何上游服务器，因此 `be_decoy` 下**不需要写 `server` 行**（`haproxy -c` 对该短路 backend 配置有效；个别版本可能打印提示性 warning，只要退出码为 0 即有效）。日志中这类请求的典型特征是：backend 字段（`%b`）为 `be_decoy`、server 字段（`%s`）为 `<NOSRV>`、状态码 `st=404`、响应字节数 `bytes` 恒定等于 `<DECOY_404>` 文件长度、TCP 建连耗时 `Tc` 为 `-1`（未发生上游建连）。`file <DECOY_404>` 的读取发生在**配置解析/启动/重载时**，文件内容被载入内存后按请求直接回放；运行期间直接改 `<DECOY_404>` 磁盘文件内容**不会生效**，必须重新执行 `haproxy -c` 通过后 reload/restart 进程。另外 `<DECOY_404>` 若权限过严（如 `0600 root` 而 HAProxy 降权运行）会导致启动或 `-c` 校验报权限错；若启用 `global` `chroot`，还要注意文件路径与 chroot 内可见性的关系（本卡默认不配 `chroot`，路径按宿主机真实文件系统解析）。
10. **三个超时各自管一段空闲，不是整条请求的总时限**：`timeout connect 3s` 限制 HAProxy 向上游 `<C2_HOST>:<C2_PORT>` 发起 TCP（或上游 TLS）建连的等待上限，超时回 503/504 视阶段与日志 `term` 码而定；`timeout server 30s` 限制已建连后等待后端发送数据的**最大空闲间隔**（非整个响应体总时长，后端只要持续吐字节就不算空闲超时），一旦触发客户端收到 **504 Gateway Time-out**；`timeout client 60s` 限制等待客户端发送后续请求数据或读取响应的最大空闲时间，超时由 HAProxy 关闭与客户端的连接。易错点是长轮询场景：`timeout server 30s` 与后端把请求挂起 30s 才回包的设计贴得太紧，网络抖动或后端调度延迟很容易让 HAProxy 先超时回 504，若后端长轮询上限为 30s，生产应把 `timeout server` 调到大于该上限（本卡按清单行固定写 `30s`，靶场验证时选择短响应测试接口即可避开）。三个超时放在 `defaults` 段，对未单独覆盖的 `fe_https`、`be_c2` 同时生效。
11. **`option httplog` 与 `log-format`、`log` 指令的分工**：`option httplog` 开启 HTTP 日志模式并采集请求方法/URI、状态码、字节数与各阶段时延；`global` 里的 `log stdout format raw local0 info` 加 `defaults` 里的 `log global` 决定日志**发往哪里**——本卡使用 `stdout` 日志目标，适合前台运行 `haproxy -db -f <HAPROXY_CFG>`（或 systemd 接管标准输出到 journald），不要再叠加 `daemon` 关键字（后台守护化后 stdout 脱离终端，HAProxy 会给出日志目标不可用类提示）。若靶场用传统 syslog/rsyslog，可把 `global` 的 `log` 行改为 `log /dev/log local0 info` 并确保 chroot 内存在 `/dev/log` socket。模板用自定义 `log-format` 覆盖默认 httplog 列格式，显式加入 `sni=%{+Q}[ssl_fc_sni]`、`host=%{+Q}[req.hdr(host)]`、`ua=%{+Q}[req.hdr(User-Agent)]`、`path=%{+Q}[path]` 与 `st=%ST`、`%b/%s`，其中 `%{+Q}[...]` 会在输出时加双引号并做日志安全转义，避免客户端在 UA 里塞引号或控制字符破坏字段边界；`-c` 只检查配置语法，不会真的写访问日志。
12. **`haproxy -c -f <HAPROXY_CFG>` 是离线配置校验，不是连通性或攻击测试**：`-c` 只做语法解析与配置一致性检查，包括 `use_backend`/`default_backend` 引用的 backend 是否存在、ACL 名称是否已定义、`crt <SITE_CERT>` 证书与私钥能否加载、`file <DECOY_404>` 能否读取、超时与端口参数是否合法等；它**不会绑定 443 端口、不会启动工作进程、不会连接 `<C2_HOST>:<C2_PORT>`、不会发健康检查**。因此「`haproxy -c` 返回 0」只证明配置可加载，不证明后端可达或 ACL 运行结果符合预期；运行期行为要靠前台启动 HAProxy 后用 `curl --resolve` 发对照请求并核对访问日志。原生 `haproxy -c` 的退出码为 `0`（通过）或 `1`（配置无效）；配套脚本 `render_haproxy.py` 在调用它之前先做 D02 四层配置合并、占位符格式与防注入校验、模板残留 `<...>` 检查，并把结果统一映射为 D02 的 `0–4` 退出码与 `E_*` 短码写到 `stderr` 的 JSON Lines 中。

## 配置、占位符与日志

四层注入顺序为 `命令行参数 > 环境变量 CSKF_<NAME> > JSON 配置文件字段（--config / CSKF_CONFIG，默认 ./cskf.json）> 内置靶场默认值`。HAProxy 原生只读 `haproxy.cfg`（不直接读 `cskf.json`），因此四层合并由 `render_haproxy.py` 完成后再渲染出 `<HAPROXY_CFG>`；直接在编辑器里替换 `haproxy.cfg.in` 中的 `<...>` 也是合法用法，只要最终经 `haproxy -c -f` 校验通过。下表只列本卡用到的 D02 固定占位符 4 个与清单行/校验命令指定的本卡扩展占位符 7 个；扩展占位符尚未登记 D02 第 2 节表（写卡时回填 D02/D18 登记），其四层命名沿用 D02 规则（JSON 字段小写下划线、环境变量 `CSKF_` 加字段大写）。所有默认值只指向回环、`.test` 保留域名或本地相对路径，不是可部署的真实值。

| 占位符 | 类型与靶场默认值 | JSON 字段 | 环境变量 | 命令行参数（脚本） | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host（D02），默认 `127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `--c2-host` | `backend be_c2` 的 `server c2 <C2_HOST>:<C2_PORT> check` 上游地址；脚本额外限定为回环/RFC1918 私网 IP 或 `.test` 结尾域名，拒绝公网 IP 与未限定占位 |
| `<C2_PORT>` | uint16（D02），默认 `8443` | `c2_port` | `CSKF_C2_PORT` | `--c2-port` | 上游端口；1–65535；`server` 默认走明文 HTTP，靶场应指向本机/私网明文 HTTP 测试服务端口，或给 `server` 加 `ssl` |
| `<CONFIG_FILE>` | path（D02），默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置入口；≤1 MiB、UTF-8 无 BOM、无重复键、顶层对象；显式指定但不存在退出 1（`E_ARG`） |
| `<LOG_LEVEL>` | enum（D02），默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 仅控制 `render_haproxy.py` 自身写向 `stderr` 的 D02 JSONL 日志级别（`DEBUG`/`INFO`/`WARN`/`ERROR`），不改变 HAProxy 访问日志 |
| `<SITE_CERT>` | path（本卡清单行），默认 `./certs/site.pem` | `site_cert` | `CSKF_SITE_CERT` | `--site-cert` | `bind ... ssl crt` 的 PEM bundle（证书+私钥拼接）；≤260 字符，不含空白与引号；SAN 须含 `<ALLOWED_SNI>`；权限 0600，不提交 |
| `<ALLOWED_SNI>` | host（本卡清单行），默认 `edge.lab.test` | `allowed_sni` | `CSKF_ALLOWED_SNI` | `--allowed-sni` | `acl ok_sni ssl_fc_sni -i` 精确匹配值（`-i` 忽略大小写）；1–253 字符合法 DNS 域名，无端口与尾点，使用 `.test` 保留域 |
| `<ALLOWED_UA_TOKEN>` | string（本卡清单行），默认 `CSKF-LabAgent/1.0` | `allowed_ua_token` | `CSKF_ALLOWED_UA_TOKEN` | `--allowed-ua-token` | `acl ok_ua hdr_sub(User-Agent) -i` 的子串 token；1–128 字符可见非空白 ASCII，首字符字母/数字（拒绝 `-` 开头防标志注入） |
| `<URI_PREFIX>` | string（本卡清单行），默认 `/api/v1/` | `uri_prefix` | `CSKF_URI_PREFIX` | `--uri-prefix` | `acl ok_path path_beg` 前缀，区分大小写、不含 query；以 `/` 开头，1–256 字符 `[A-Za-z0-9._~/-]`，建议带尾斜杠防 `/api/v1x` 误命中 |
| `<ALLOWED_HOST>` | host（本卡清单行），默认 `edge.lab.test` | `allowed_host` | `CSKF_ALLOWED_HOST` | `--allowed-host` | `acl ok_host hdr(host) -i` 精确匹配值；格式同 `<ALLOWED_SNI>`；默认与 SNI 同名以便一键自检，改成另一 `.test` 名可做「SNI/Host 不同但各自命中」实验 |
| `<DECOY_404>` | path（本卡清单行），默认 `./decoy_404.html` | `decoy_404` | `CSKF_DECOY_404` | `--decoy-404` | `http-request return ... file` 在启动/重载时读入的诱饵 HTML 文件路径；≤260 字符且无空白；HAProxy 运行用户可读；脚本加 `--write-decoy` 可在文件不存在时写入默认测试页 |
| `<HAPROXY_CFG>` | path（本卡清单行校验参数），默认 `./haproxy.cfg` | `haproxy_cfg` | `CSKF_HAPROXY_CFG` | `--haproxy-cfg` | 渲染输出的最终 HAProxy 配置路径，`haproxy -c -f <HAPROXY_CFG>` 直接校验它；≤260 字符且无空白 |

脚本专有参数（不属于 D02 占位符）：`--template <path>`（HAProxy 模板路径，默认 `./haproxy.cfg.in`）、`--listen-bind <addr:port>`（默认 `*:443`，只把模板 `bind *:443` 的监听地址端口部分替换为指定值，可设 `127.0.0.1:443` 或 `127.0.0.1:8443` 收敛回环/非特权端口）、`--haproxy-bin <path>`（默认 `haproxy`）、`--write-decoy`（`<DECOY_404>` 不存在时生成默认诱饵页）、`--no-check`（只渲染并写文件，不调用 `haproxy -c`）、`--selftest`（只读自检：合并并校验配置、检查模板必需指令与占位符渲染，不写任何文件、不调用 `haproxy`、不联网）、`--help`。

合并与失败规则：默认路径 `./cskf.json` 不存在时跳过 JSON 层继续合并；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在退出 1（`E_ARG`），读取权限被拒退出 4（`E_PERM`）；JSON 语法错误、含 UTF-8 BOM、非 UTF-8、含重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；已知 JSON 字段类型不符（如 `c2_port` 不是整数、字符串字段给了数字）退出 3（`E_VERIFY`）；合并后的取值格式非法（域名不合法、端口越界、`c2_host` 为公网 IP、token 含空白/首字符 `-`、路径含空白或控制字符、`log_level` 非枚举）退出 1（`E_ARG`）；模板缺必需指令、缺预期占位符或渲染后仍残留 `<...>` 退出 3（`E_VERIFY`）；写 `haproxy.cfg` 或诱饵文件权限不足退出 4（`E_PERM`）；`haproxy` 二进制不在 PATH 退出 1（`E_NOT_FOUND`），`haproxy -c` 超时退出 2（`E_TIMEOUT`），`haproxy -c` 返回非 0 退出 3（`E_VERIFY`）。脚本任何情况下都不打印私钥内容、不打印完整 JSON 配置原文，未知 JSON 字段只记一条不含字段名与值的 `WARN`。

隔离靶场 `cskf.json` 示例（仅本卡用到的字段；合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "site_cert": "./certs/site.pem",
  "allowed_sni": "edge.lab.test",
  "allowed_ua_token": "CSKF-LabAgent/1.0",
  "uri_prefix": "/api/v1/",
  "allowed_host": "edge.lab.test",
  "decoy_404": "./decoy_404.html",
  "haproxy_cfg": "./haproxy.cfg",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`<C2_HOST>:<C2_PORT>` 应指向靶场自建明文 HTTP 测试服务（例如回环上的 Python `http.server` 类测试端点，注意其根路径返回 200 即可用于正向测试），若后端是 HTTPS 端口需先按易错点 7 调整 `server` 行；`<SITE_CERT>` 由靶场自签证书与私钥拼接生成，测试后连同 `<DECOY_404>`、渲染出的 `<HAPROXY_CFG>` 一起删除，不提交入库。
检测/噪声：脚本读取 `cskf.json` 只在主机上产生一次文件读（Sysmon 10 默认不记普通文件读，Linux auditd `openat` 规则覆盖时可见）；`config.loaded` 只记合并后的日志级别与路由开关摘要，不打印文件路径以外的配置原文、不打印任何证书或私钥内容。

`render_haproxy.py` 在 `stderr` 输出 D02 第 4 节 JSON Lines（UTF-8 无 BOM、每行一个完整 JSON 对象、单条 ≤4 KiB、可选字段缺省不输出 `null`）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `haproxy-acl-render`）、`event`、`session_id`（恒 `""`）、`task_id`（恒 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown_field`、`uri.prefix_boundary`、`decoy.written`、`decoy.skipped`、`config.rendered`、`haproxy.check_failed`、`haproxy.check_ok`、`selftest.begin`、`selftest.ok`、`fatal`。注意：这些 JSONL 是**渲染脚本**的操作日志；HAProxy **运行期访问日志**由 `frontend fe_https` 的 `option httplog` + `log-format` 经 `global` 的 `log stdout format raw local0 info` 输出（明文文本行而非 D02 JSONL，字段口径见代码段 1–2 与「对应检测观测」），两者不要混在一个文件里按同一 schema 解析。

虚构的成功渲染与自检日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"haproxy-acl-render","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config merged: log_level=INFO bind=*:443"}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"haproxy-acl-render","event":"decoy.written","session_id":"","task_id":"","rc":0,"msg":"default decoy html created","bytes":196}
{"ts":"2026-12-23T08:00:00.128Z","level":"INFO","component":"haproxy-acl-render","event":"config.rendered","session_id":"","task_id":"","rc":0,"msg":"haproxy config rendered; all placeholders resolved","bytes":4820}
{"ts":"2026-12-23T08:00:00.145Z","level":"INFO","component":"haproxy-acl-render","event":"haproxy.check_ok","session_id":"","task_id":"","rc":0,"msg":"haproxy -c -f passed","duration_ms":17}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的临时文件或管道，用完删除，不提交入库；每行可用 `jq -c .` 校验为合法 JSON 对象。
检测/噪声：脚本自产 JSONL 不反映网络攻击行为本身，只反映配置生成与离线校验动作；`msg`/`err` 不含私钥、令牌与请求体，失败时 `err` 只摘取 `haproxy -c` 诊断文本尾部的单行短句（剔除换行并截断）。

| 退出码 | 短码 | 触发场景（本卡脚本与 `haproxy -c` 的实际对应） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过（模板必需指令与占位符合并渲染核对无误）；正常渲染写出 `<HAPROXY_CFG>` 且 `haproxy -c -f` 返回 0（或 `--no-check` 时渲染写出成功） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知命令行参数或缺值（含 `--log-level` 非枚举）；显式 `--config` 文件不存在；`<C2_PORT>` 非整数或越界；`<C2_HOST>` 为公网 IP/非法主机名；`<ALLOWED_SNI>`/`<ALLOWED_HOST>` 非合法域名；`<URI_PREFIX>` 不以 `/` 开头或含非法字符；`<ALLOWED_UA_TOKEN>` 为空、含空白/引号或首字符 `-`；文件路径含空白/控制字符/超长；`haproxy` 二进制在 PATH 中不存在（`E_NOT_FOUND`） |
| 2 | `E_TIMEOUT` / `E_INTERNAL` | 子进程 `haproxy -c` 在 15 秒内未返回（`E_TIMEOUT`）；读取模板/运行子进程发生非权限、非超时的未预期 OS 错误（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、UTF-8 BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；JSON 已知字段类型不符（如 `c2_port` 为字符串、`site_cert` 为整数）（`E_VERIFY`）；模板缺少必需指令或预期占位符、渲染后残留 `<...>`（`E_VERIFY`）；`haproxy -c` 返回非 0（证书/私钥无法加载、ACL 或 backend 引用错误、`<DECOY_404>` 不可读或语法错误，`E_VERIFY`） |
| 4 | `E_PERM` | `cskf.json` 或模板文件读取权限被拒；`<DECOY_404>` 或 `<HAPROXY_CFG>` 写入权限被拒；启动 `haproxy` 可执行文件权限不足 |

构建：`python3 render_haproxy.py --config cskf.json --template haproxy.cfg.in --write-decoy`（依赖 Python 3.11+、HAProxy 2.8 LTS 或 3.0+、OpenSSL 3.x 编译的 HAProxy；把四层合并值渲染进模板写出 `./haproxy.cfg`、在 `<DECOY_404>` 不存在时写出默认 404 页，随后执行 `haproxy -c -f ./haproxy.cfg`；运行期启动命令为前台 `haproxy -db -f ./haproxy.cfg`，绑定 443 需 root 或 `CAP_NET_BIND_SERVICE`；不提交 `haproxy.cfg`、证书与私钥产物）。
校验：`haproxy -c -f <HAPROXY_CFG>`（HAProxy 2.8+/3.0+；退出 0 表示配置语法、ACL/backend 引用、`<SITE_CERT>` PEM 证书私钥与 `<DECOY_404>` 文件加载全部通过，原生失败退出 1；写卡方未实机执行；不启动监听的只读预检可用 `python3 render_haproxy.py --selftest --config cskf.json` 与 `jq -e . cskf.json >/dev/null`，均退出 0 即通过）。

靶场最小自检流程（全部命令在本机回环与临时目录内完成）：先按易错点 1 的 OpenSSL 命令生成 `site.pem`（若 `<ALLOWED_HOST>` 与 `<ALLOWED_SNI>` 不同，确认 SAN 同时包含两者）；用 `python3 -m http.server 8443 --bind 127.0.0.1 --directory ./decoy_upstream_www` 在回环起一个临时明文 HTTP 服务作为 `be_c2` 上游（目录下放一个返回 200 的测试文件；不用此测试服务时改用自有测试后端并同步改 `c2_port`）；执行 `构建：` 行生成并校验 `haproxy.cfg`，再以有权限的用户运行 `haproxy -db -f ./haproxy.cfg`（绑定 443）或加 `--listen-bind 127.0.0.1:8443` 后用 `haproxy -db -f ./haproxy.cfg`（普通用户回环端口；若选非特权端口需在 HAProxy 未以非特权端口降权限制时运行，且客户端 URL 端口同步改）。随后用 `curl --cacert cert.pem`（自签测试证书作信任根时需其具备 CA:TRUE 或用系统/靶场测试 CA 签发，或仅在回环自签测试中用 `curl -k` 显式跳过证书校验观察 ACL 行为）做五组对照：① `curl -k --resolve edge.lab.test:443:127.0.0.1 -A 'CSKF-LabAgent/1.0' https://edge.lab.test/api/v1/ping`（`--resolve` 走 SNI `edge.lab.test`，UA、路径、Host 全部命中，后端可达时应回上游 200）；② 去掉 `-A` 用默认 curl UA（`ok_ua` 不命中 → 404 且字节数等于 `<DECOY_404>`）；③ 把 URL 换成 `/robots.txt` 或 `/api/v10/ping`（`ok_path` 不命中 → 404）；④ `curl -k -A 'CSKF-LabAgent/1.0' https://127.0.0.1/api/v1/ping` 不带 SNI（`ok_sni` 不命中 → 404）；⑤ `curl -k --resolve other.lab.test:443:127.0.0.1 -A 'CSKF-LabAgent/1.0' -H 'Host: edge.lab.test' https://other.lab.test/api/v1/ping`（SNI 为 `other.lab.test`、Host 为 `edge.lab.test`，`ok_sni` 不命中 → 404，`log-format` 里可同条看到 `sni="other.lab.test"` 与 `host="edge.lab.test"` 不一致）。每条对照请求的判定都同时看客户端 HTTP 状态码与 HAProxy 访问日志行的 `b/%s`（`be_c2/c2` 对 `be_decoy/<NOSRV>`），避免把上游自身返回的 404 与重定向器回退 404 混淆。

## 代码单元

代码单元涉及两个文件：HAProxy 模板 `haproxy.cfg.in`（第 1–4 段）与渲染/自检脚本 `render_haproxy.py`（第 5–8 段）。按小节顺序分别拼合同一文件的全部代码块（去掉每块首行「文件名 + 第 n/N 段」段标注注释），即分别得到完整的 `haproxy.cfg.in` 与完整的单文件 `render_haproxy.py`；前者替换占位符后可被 `haproxy -c -f` 校验，后者可用 `python3 -m py_compile render_haproxy.py` 语法编译并通过 `--selftest` 自检。每段给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。

### 1. `global` 与 `defaults`：日志去向、默认代理模式与三个超时

本段是 `haproxy.cfg.in` 的第 1/4 段，定义全局段（stdout 日志目标、运行进程数、连接队列上限、TLS 最低版本与禁用弱协议选项）与默认段（`mode http` 默认模式、`log global`、TCP 连接/服务端/客户端三超时）。清单行要求的 `mode http` 与 `option httplog` 还会在 `frontend fe_https` 内显式各写一次，便于单读前端段时自明；全局默认不写 `daemon` 与 `chroot`，保证 `log stdout` 在前台 `-db` 运行时直达标准输出、文件路径按宿主机真实文件系统解析。

用途：提供 HAProxy 进程级日志、TLS 基线与全局默认超时配置，供 `fe_https`、`be_c2` 继承。
```haproxy
# haproxy.cfg.in 第 1/4 段：global 与 defaults（日志、TLS 基线、默认超时）
# ============================================================================
# HAProxy 条件转发与回退配置模板（R-C2X-98，仅用于自有域名与已授权隔离靶场）
# 文件说明：
#   本文件为模板，含 <SITE_CERT>、<ALLOWED_SNI> 等尖括号占位符，不能直接启动。
#   先用 python3 render_haproxy.py 渲染（或直接文本替换占位符），再执行：
#       haproxy -c -f ./haproxy.cfg
#   注意：HAProxy 的 ssl 支持依赖编译时启用 OpenSSL（可用 haproxy -vv 查看 OpenSSL 版本）。
#   本卡不写真实域名、公网 IP、令牌与私钥；示例默认值全部为 .test 或 127.0.0.1。
# ============================================================================

global
    # 日志目标设为标准输出 stdout，facility 用 local0，级别 info。
    # 只有在前台运行（haproxy -db -f ...，本卡不加 daemon 关键字）或 systemd 接管 stdout 时可见；
    # 若改用传统 syslog，替换为 log /dev/log local0 info 并确保 /dev/log socket 可读可写。
    log stdout format raw local0 info

    # 工作进程数：固定为 1，便于靶场中把访问日志顺序与实验请求一一对应，也避免多进程轮转日志分散。
    nbproc 1

    # 全局并发连接上限：4096 足够单机回环靶场使用，同时防止异常洪泛把靶场 fd 耗尽。
    maxconn 4096

    # TLS 基线：禁止 SSLv2/SSLv3/TLSv1.0/TLSv1.1 时代的弱选项，最低 TLS 版本设为 TLSv1.2。
    # ssl-default-bind-options 作用于所有带 ssl 的 bind 行（即本卡的 fe_https）。
    ssl-default-bind-options no-sslv3 no-tlsv10 no-tlsv11
    ssl-default-bind-ciphers ECDHE+AESGCM:ECDHE+CHACHA20:!aNULL:!eNULL:!MD5:!DSS
    ssl-default-bind-options ssl-min-ver TLSv1.2

    # 说明：故意不写 user/group/chroot/daemon。
    # 1) 不加 chroot：<SITE_CERT> 与 <DECOY_404> 的路径直接按宿主机真实路径在启动解析时读取；
    # 2) 不加 daemon：与上面的 log stdout 配套，便于用终端或 journald 实时观察 httplog；
    # 3) 生产环境若需降权与 chroot，应先在外部以 root 完成证书/诱饵文件加载检查，再配 user/group。

defaults
    # 日志继承 global 中定义的 stdout 目标。
    log global

    # 默认代理模式为 http（第 7 层）；前端仍显式写一次 mode http 以自明。
    mode http

    # 清单行要求的三个超时（写于 defaults，fe_https 与 be_c2 未覆盖时共同继承）：
    # timeout connect：HAProxy 连接 <C2_HOST>:<C2_PORT> 上游建连的最长等待时间，3s 快速失败。
    # 注意：健康检查的建连超时也受 connect/check 超时规则约束，未设 timeout check 时回退到 connect 超时逻辑。
    timeout connect 3s

    # timeout server：与后端建立连接后，等待后端发来响应数据的最大空闲时间，30s。
    # 它不是整个请求总时长；长轮询接口若挂起 30s 才回包会与本值贴边而偶发 504，生产应加大余量。
    timeout server 30s

    # timeout client：等待客户端发送请求后续数据或读取响应的最大空闲时间，60s。
    # 慢客户端（迟迟不发完头或读完响应）在 60s 空闲后被断开，释放 HAProxy 连接槽位。
    timeout client 60s

    # 连接与失败保护默认值说明（保持精简，不额外覆盖清单行参数）：
    # - 未设 option httpchk：server ... check 默认做 TCP connect 健康检查，不发送 HTTP 请求；
    # - 未设 option forwardfor：不向 be_c2 注入 X-Forwarded-For，后端看到的源 IP 恒为重定向器地址；
    # - 未设 retries：沿用 HAProxy 默认重试行为（默认重试连接阶段错误），不跨后端重试。
```
条件：见卡头前提；本段无尖括号占位符，拼合后仍是模板的一部分；运行用户需能写 stdout 或配置 syslog 目标，且 HAProxy 编译时须含 OpenSSL 支持（`haproxy -vv` 可见 `Built with OpenSSL`）。
检测/噪声：本段本身不产生网络流量；`ssl-min-ver TLSv1.2` 会让仅支持 TLSv1.0/1.1 的老旧客户端在 TLS 握手阶段失败（HAProxy error log 或客户端握手报错，不进入七层 404 日志），排查「请求根本没出现在访问日志里」时应先核对客户端 TLS 版本；`maxconn 4096` 在靶场正常实验不会触发。

### 2. `frontend fe_https`：443 TLS 监听、自定义日志格式与四项 ACL 定义

本段是 `haproxy.cfg.in` 的第 2/4 段，进入 `frontend fe_https`，按要求写入 `bind *:443 ssl crt <SITE_CERT>`、`mode http`、`option httplog` 和自定义 `log-format`（显式输出 SNI、Host、UA、路径、状态码、后端/服务器名与各阶段耗时），随后定义 `ok_sni`、`ok_ua`、`ok_path`、`ok_host` 四个 ACL。ACL 定义本身只是命名表达式，不会在定义时生效，只有被下一节的 `use_backend` 引用后才参与路由。

用途：在 443 终结 TLS 并定义日志观测字段与 SNI/UA/路径/Host 四个命名 ACL。
```haproxy
    # 绑定所有 IPv4 接口的 443 端口并启用 TLS，证书与私钥从 <SITE_CERT> PEM bundle 读取。
    # 权限前提：Linux 上绑定 <1024 端口需 root 或 CAP_NET_BIND_SERVICE。
    # 隔离边界：* 表示全网卡监听，只能在防火墙隔离的靶场使用；纯回环实验建议渲染时用
    #           --listen-bind 127.0.0.1:443（或普通用户 --listen-bind 127.0.0.1:8443）收敛监听面。
    bind *:443 ssl crt <SITE_CERT>

    # 第 7 层 HTTP 模式：解密 TLS 后解析 HTTP 请求行与请求头，才能使用 hdr_sub/path_beg/hdr。
    mode http

    # 开启 HTTP 日志模式（采集请求行、状态码、字节数与各阶段时延）。
    # 日志发送目的地由 defaults 的 log global → global 的 log stdout 决定。
    option httplog

    # 自定义访问日志列格式（替代 option httplog 默认 CLF 列，HTTP 采集行为仍保留）：
    #   %ci:%cp          客户端 IP:源端口（连到 HAProxy 的真实来源）
    #   [%t]             请求接收时间戳
    #   %ft %b/%s        前端名 / 选中后端名 / 选中服务器名（诱饵本地应答时服务器名为 <NOSRV>）
    #   st=%ST           HTTP 响应状态码（上游 200、诱饵 404、故障 502/503/504 都在这里区分）
    #   bytes=%B         响应总字节数（固定 404 页 bytes 恒定，是识别诱饵回退的强特征）
    #   t=%Tw/%Tc/%Tt    排队耗时 / 上游 TCP 建连耗时 / 总耗时（ms；本地短路未建连时 Tc 常为 -1）
    #   term=%tsc        4 字符终止状态码（判断连接是正常结束、超时还是被重置）
    #   sni/host/ua/path 分别取 TLS ClientHello SNI、Host 头、UA 头、纯路径（不含 query）
    # %{+Q}[...] 为日志格式标志：输出时自动包裹双引号并转义特殊字符，防止 UA 注入伪造日志列。
    log-format "%ci:%cp [%t] %ft %b/%s st=%ST bytes=%B t=%Tw/%Tc/%Tt term=%tsc sni=%{+Q}[ssl_fc_sni] host=%{+Q}[req.hdr(host)] ua=%{+Q}[req.hdr(User-Agent)] path=%{+Q}[path]"

    # ---- ACL 1：TLS SNI 白名单 ----
    # ssl_fc_sni：取前端连接 ClientHello 的 server_name 扩展；未发送 SNI 时为空串。
    # -i：忽略大小写比较；默认匹配方法为 str（精确字符串相等），非子串、非通配符。
    # 期望输入 <ALLOWED_SNI>：纯域名（如 edge.lab.test），不带端口与结尾点。
    acl ok_sni ssl_fc_sni -i <ALLOWED_SNI>

    # ---- ACL 2：User-Agent 子串白名单 ----
    # hdr_sub(User-Agent)：括号内是 HTTP 头名，预绑定默认匹配方法 sub（子串包含）。
    # -i：忽略大小写；因此子串 token 只要作为 UA 的一部分出现即命中，不要求整串相等。
    # 注意：<ALLOWED_UA_TOKEN> 若过短或过于通用，浏览器/爬虫 UA 可能偶然包含相同子串。
    acl ok_ua hdr_sub(User-Agent) -i <ALLOWED_UA_TOKEN>

    # ---- ACL 3：URL 路径前缀白名单 ----
    # path_beg：取请求路径（不含 ? 后查询串）并做前缀匹配；清单行未加 -i，故区分大小写。
    # 注意前缀边界：path_beg /api/v1 也会匹配 /api/v10；模板默认给 <URI_PREFIX> 带尾斜杠规避。
    acl ok_path path_beg <URI_PREFIX>

    # ---- ACL 4：Host 头白名单（清单行「可加」项；本模板默认定义并在下节引用）----
    # hdr(host)：取 Host 请求头原值（若客户端发 Host: name:443 会包含端口）；-i 忽略大小写。
    # 精确匹配（str）：默认 <ALLOWED_HOST> 不要带端口，除非客户端一律发带端口的 Host。
    # 重要：本行一旦在下节 use_backend 的 if 条件中被引用，就成为必填条件之一；
    #       若只想做三项过滤（SNI+UA+路径），需同时修改下节 use_backend 的 ACL 列表。
    acl ok_host hdr(host) -i <ALLOWED_HOST>
```
条件：见卡头前提；本段需拼在第 1 段 `defaults` 之后（缩进行归属紧随其前的 `frontend fe_https`，HAProxy 配置不用花括号而靠段首关键字划分作用域）；`<SITE_CERT>`、`<ALLOWED_SNI>`、`<ALLOWED_UA_TOKEN>`、`<URI_PREFIX>`、`<ALLOWED_HOST>` 须已替换为合法值。
检测/噪声：本段定义了被引用后真正生效的路由条件；任何落到本前端但稍后未通过 ACL 的请求都会生成一条 `b=be_decoy`、`s=<NOSRV>`、`st=404` 的访问日志（前提：客户端完成了 TLS 握手并发出 HTTP 请求；TLS 握手失败如证书不受信客户端主动中断，只出现在 error log 或客户端侧，不产生 httplog 请求行）；日志含客户端 UA 与路径，靶场结束按「清理与回滚」删除或脱敏。

### 3. `frontend fe_https`：`use_backend` 条件组合与 `default_backend` 回退

本段是 `haproxy.cfg.in` 的第 3/4 段，仍属于 `frontend fe_https` 作用域（接着第 2 段的缩进行），写入清单行的 `use_backend be_c2 if ok_sni ok_ua ok_path ok_host` 和 `default_backend be_decoy`。注释中给出四项真值组合与「只用三项 ACL」「排除 Host 检查」时的替代写法（注释行不会被 HAProxy 执行），方便学习者安全做对照实验。

用途：把四项 ACL 的组合判定落到具体后端选择，未命中一律兜底到诱饵后端。
```haproxy
    # ---- 后端选择规则：use_backend 自上而下匹配，首条命中生效，全部未命中走 default_backend ----
    #
    # 清单行主规则：ok_sni AND ok_ua AND ok_path AND ok_host 四项同时成立才选中 be_c2。
    # HAProxy 的 if 条件语法：空格分隔多个 ACL 名为 AND；or 关键字表示 OR；! 前缀表示 NOT。
    # 例如 ok_sni ok_ua ok_path !ok_host 表示前三项满足且 Host 不匹配（本卡不用否定式）。
    #
    # 组合真值表（默认四项 AND 配置下）：
    #   ok_sni | ok_ua | ok_path | ok_host || 选中后端     | 响应来源与典型状态码
    #   -------+--------+---------+---------++--------------+--------------------------------
    #     1    |   1    |    1    |    1    || be_c2        | 上游服务（正常时 200，故障 502/503/504）
    #     0    | 任意   |   任意  |   任意  || be_decoy     | HAProxy 本地 http-request return 404
    #   任意   |   0    |   任意  |   任意  || be_decoy     | HAProxy 本地 404（含默认 curl UA）
    #   任意   | 任意   |    0    |   任意  || be_decoy     | HAProxy 本地 404（含 / 扫描路径）
    #   任意   | 任意   |   任意  |    0    || be_decoy     | HAProxy 本地 404（Host 错或未带）
    #
    # 常见对照实验变体（改配置前先停进程，改完必须重新跑 haproxy -c -f，再 reload/重启）：
    #
    # 变体 A：仅三项 ACL（SNI + UA + 路径，不要求 Host 匹配）——将下一行改为：
    # use_backend be_c2 if ok_sni ok_ua ok_path
    #   适用观察：客户端 Host 写任意值（甚至与 SNI 不同）但只要 SNI/UA/路径对，仍能拿到上游 200；
    #   检测意义：此时日志中 Host 与 SNI 解耦，Host 字段不再是白名单判据，需要外部把 ssl/host 对照。
    #
    # 变体 B：把 ok_host 独立成一条按 Host 兜底或拒绝的规则（仅教学示例，不与主规则混用）：
    # use_backend be_decoy if !ok_host
    # use_backend be_c2 if ok_sni ok_ua ok_path
    #   注意顺序：第二条放在第一行之前时，!ok_host 那条会优先命中并短路，三条条件根本轮不到判定。
    #   这演示了「use_backend 顺序即优先级」的易错点，也说明为什么不能靠 default_backend 替代规则顺序。
    #
    # 变体 C：误用 OR 反例（禁止当正常配置使用）——
    # use_backend be_c2 if ok_ua or ok_path
    #   后果：只要 UA 含 token（哪怕路径是 /）或路径对（哪怕 UA 是 curl），都会直达 be_c2，白名单形同虚设。
    #   防守侧排查配置时，看到 use_backend 的 if 行出现 or，应优先核对是否扩大放行面。
    use_backend be_c2 if ok_sni ok_ua ok_path ok_host

    # 默认回退后端：当上面所有 use_backend 条件均未命中时使用。
    # 它只在「ACL 路由未命中」时兜底；若已命中 be_c2 但上游宕机（503）或超时（504），
    # HAProxy 不会自动改走 default_backend，而是直接把上游错误状态码返回客户端。
    default_backend be_decoy

    # 前端路由补充说明（不改变清单行行为）：
    # 1) http-request 类规则（如本卡 be_decoy 内的 http-request return）在请求被分到对应 backend 后执行；
    #    而 use_backend/default_backend 属于请求路由阶段，先选出 backend，再运行该 backend 的 http-request 规则。
    # 2) 因此请求即使进了 be_decoy，也不会产生任何到 <C2_HOST> 的连接，所有观测数据都来自 HAProxy 本机进程。
```
条件：见卡头前提；本段紧接第 2 段、同属 `frontend fe_https` 作用域，`be_c2` 与 `be_decoy` 在第 4 段定义（HAProxy 允许 `use_backend`/`default_backend` 引用文件中稍后定义的 backend 名称，只要最终文件中存在同名 backend 即可）；做变体实验时一次只改一处并保留原始配置备份。
检测/噪声：本段路由直接决定访问日志里 `b` 字段是 `be_c2` 还是 `be_decoy`；防守者可按时间窗统计同一客户端 IP 的 `be_decoy` 404 比例：正常浏览器混入大量首页/静态资源请求若不在 `<URI_PREFIX>/` 下，也会全落 404（误报来源之一），所以判据要同时看 SNI、UA、Host 组合与后续是否有周期性命中 `be_c2` 的 200，而不是单独看 404 多。

### 4. `backend be_c2` 与 `backend be_decoy`：健康检查上游与本地 404 诱饵

本段是 `haproxy.cfg.in` 的第 4/4 段，也是模板最后一段。`be_c2` 用 `server c2 <C2_HOST>:<C2_PORT> check` 定义单台后端并开启 TCP 健康检查，默认以明文 HTTP 转发；`be_decoy` 不写任何 `server`，用 `http-request return status 404 content-type text/html file <DECOY_404>` 在 HAProxy 内部直接返回诱饵文件。

用途：定义被放行的真实上游组与未命中请求的本地回退应答。
```haproxy
backend be_c2
    # 唯一上游服务器：名称为 c2（访问日志 %s 字段在命中并连接时显示 c2），地址 <C2_HOST>:<C2_PORT>。
    # check：启用主动健康检查。默认（未写 httpchk）为 TCP connect 探测，按默认 inter 周期探测端口存活。
    # 观测点：即使没有任何客户端命中 be_c2，HAProxy 仍会持续按该周期向 <C2_HOST>:<C2_PORT> 发起短 TCP 连接；
    #         可用 ss -tn state established '( dport = :<C2_PORT> )' 或网络侧 Zeek conn.log 观察源为 HAProxy 的周期连接。
    # 协议注意：本行未写 ssl 关键字，HAProxy 到上游使用明文 HTTP；若 <C2_PORT> 只接受 HTTPS，
    #           请求会在后端握手/解析阶段失败并返回 502（不是 200，也不是诱饵 404）。
    server c2 <C2_HOST>:<C2_PORT> check

    # 可选健康检查细化（保持注释，不修改清单行默认行为）：
    #   inter 5s fall 3 rise 2    —— 每 5s 探测一次，连续 3 次失败判 DOWN，连续 2 次成功判 UP；
    #   timeout check 2s          —— 单独限制健康检查超时，避免与业务 connect 超时耦合；
    #   option httpchk GET /healthz HTTP/1.1\r\nHost:\ <C2_HOST>  —— 若后端有专门健康端点可改 HTTP 层探测。
    # 注意：改 HTTP 健康检查后，后端访问日志会出现固定路径的健康检查请求，频率固定且无真实 UA，更易被识别。
    #
    # 可选上游 TLS（仅当靶场后端明确要求 HTTPS 时，取消下一行注释并把默认行中的 server 行替换为带 ssl 的版本）：
    # server c2 <C2_HOST>:<C2_PORT> check ssl verify required ca-file ./certs/upstream-ca.pem
    #   （此处仅为说明参数位置，上游 CA 路径不在本卡主模板占位符内；启用前须先自行生成后端 CA 并另测证书链。）

    # 后端响应与请求头说明：
    # - 默认透传客户端原始 Host、User-Agent 与原始 URI（含查询串）给 <C2_HOST>:<C2_PORT>；
    #   因为 Host 与路径已通过 ACL，上游收到的 Host 通常为 <ALLOWED_HOST>（变体 A 下可为任意 Host）。
    # - 未配置 option forwardfor，后端日志中的来源 IP 恒为 HAProxy 主机 IP，客户端源 IP 只在 HAProxy 日志的 %ci 中。
    # - 若后端返回 200，访问日志行表现为：b=be_c2、s=c2、st=200、Tc>=0、bytes 为后端响应字节数。

backend be_decoy
    # 诱饵回退：不定义任何 server 行，请求在本后端入口直接被 http-request return 短路处理。
    # status 404：对外表现为普通「页面不存在」，避免 403/503 等明显拦截特征直接暴露重定向器规则。
    # content-type text/html：固定返回 HTML 类型，正文从 <DECOY_404> 文件读取。
    # file <DECOY_404>：文件内容在配置解析（启动/reload）时一次性读入内存，运行期改磁盘文件不会即时生效；
    #                   修改诱饵页后必须先 haproxy -c -f 校验，再平滑 reload（haproxy -f ... -sf <old_pid>）或重启。
    # 权限：HAProxy 进程必须能读取 <DECOY_404>；若文件 0600 属 root 而 HAProxy 降权运行，-c 或启动会报读取失败。
    http-request return status 404 content-type text/html file <DECOY_404>

    # 回退观测特征（防守判据，供日志分析直接引用）：
    # - backend=%b 为 be_decoy，server=%s 为 <NOSRV>（没有选中任何上游服务器）；
    # - st=404 且 bytes=%B 在任意不同客户端、不同错误 UA、不同错误路径之间保持完全一致（等于诱饵文件长度）；
    # - 计时字段 Tc（上游建连时间）为 -1（或未建连标记），总耗时 Tt 仅反映本地生成响应的时间；
    # - 若客户端对诱饵 404 页里的链接或子资源继续请求，因路径仍不在白名单，会反复得到同一 404，不会产生上游扇出。
    #
    # 诱饵内容安全说明：<DECOY_404> 只放纯静态文本/HTML，不引用外部第三方 URL、不嵌入脚本收集器、
    # 不包含真实组织标识或内部域名；实验使用自写简单 HTML（render_haproxy.py --write-decoy 生成的即是最小静态页）。
```
条件：见卡头前提；本段紧接第 3 段后拼合即构成完整 `haproxy.cfg.in`；运行前 `<SITE_CERT>`（含私钥 PEM bundle）与 `<DECOY_404>` 必须存在且路径正确，`<C2_HOST>:<C2_PORT>` 是靶场自建测试服务；禁止把 `<C2_HOST>` 指向公网真实服务器。
检测/噪声：本段直接产生两类可观测流量——`be_c2` 的周期性健康检查（固定源为 HAProxy、目标固定为 `<C2_HOST>:<C2_PORT>`、无应用层 UA）和客户端命中后的真实上游 HTTP 流；`be_decoy` 零上游网络连接，只在 HAProxy 本地日志留下高一致性 404 记录（同状态码、同字节数、`<NOSRV>`）。

### 5. `render_haproxy.py` 常量、默认配置、错误类型与 D02 JSONL 日志

本段是 `render_haproxy.py` 的第 1/4 段（整卡第 5 段），给出模块 docstring、标准库导入、D02 默认占位符字典、退出码短码异常类 `CardError` 与写 `stderr` 的 JSON Lines 辅助函数。所有配置值都以字符串字典 `DEFAULTS` 为最低层默认值，`c2_port` 是其中唯一的整数字段；日志函数保证只输出单行 JSON，不输出证书/私钥内容与完整配置原文。

用途：提供脚本基础常量、受控错误类型与符合 D02 第 4 节字段约束的日志输出原语。
```python
# render_haproxy.py 第 1/4 段：模块常量、默认配置、错误类型与 D02 JSONL 日志
"""HAProxy 条件转发配置渲染与离线校验工具（R-C2X-98，仅用于已授权隔离靶场）。

输入优先级：命令行 > CSKF_<NAME> 环境变量 > cskf.json（--config / CSKF_CONFIG）> DEFAULTS。
输出：渲染后的 haproxy.cfg（默认 ./haproxy.cfg）与可选默认诱饵页 decoy_404.html；
      stderr 输出 D02 第 4 节 JSON Lines，退出码取 D02 的 0-4。
安全边界：默认只允许回环/私网 <C2_HOST> 与 .test 域名；不执行请求、不发健康检查、
          仅在未加 --no-check 时以列表参数（shell=False）调用 haproxy -c -f 做离线校验。
依赖：Python 3.11+（仅标准库）；运行 haproxy -c 需 HAProxy 2.8 LTS 或 3.0+（OpenSSL 3.x）。
测试证书参考命令（OpenSSL 3.x，临时目录内执行）：
  openssl req -x509 -newkey rsa:2048 -sha256 -days 30 -noenc -keyout key.pem -out cert.pem \
    -subj "/CN=edge.lab.test" -addext "subjectAltName=DNS:edge.lab.test" \
    && cat cert.pem key.pem > site.pem && chmod 600 site.pem
"""
import argparse
import ipaddress
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# D02 组件短名：同一脚本所有日志行保持一致，仅小写字母/数字/连字符。
COMPONENT = "haproxy-acl-render"
# 默认配置路径（D02 <CONFIG_FILE> 默认值）与配置大小上限 1 MiB。
DEFAULT_CONFIG_PATH = "./cskf.json"
MAX_CONFIG_BYTES = 1048576
# haproxy -c 子进程最长等待秒数，防止异常环境卡住脚本。
CHECK_TIMEOUT_SEC = 15

# DEFAULTS 对应 D02 编译期默认宏一层（Python 解释执行，以模块常量充当默认宏层）。
# 键名与 cskf.json 字段名、argparse 参数 dest 名完全对齐，便于统一合并。
DEFAULTS = {
    "c2_host": "127.0.0.1",                  # <C2_HOST>：回环默认，渲染前限制回环/私网或 .test
    "c2_port": 8443,                         # <C2_PORT>：上游端口（server 默认明文 HTTP）
    "site_cert": "./certs/site.pem",         # <SITE_CERT>：含证书与私钥的 PEM bundle
    "allowed_sni": "edge.lab.test",          # <ALLOWED_SNI>：.test 保留域，精确 SNI 匹配
    "allowed_ua_token": "CSKF-LabAgent/1.0", # <ALLOWED_UA_TOKEN>：hdr_sub 子串 token
    "uri_prefix": "/api/v1/",                # <URI_PREFIX>：带尾斜杠避免 path_beg 前缀越界
    "allowed_host": "edge.lab.test",         # <ALLOWED_HOST>：默认与 SNI 同名，可另改做对照
    "decoy_404": "./decoy_404.html",         # <DECOY_404>：http-request return 读取的诱饵文件
    "haproxy_cfg": "./haproxy.cfg",          # <HAPROXY_CFG>：渲染输出并被 haproxy -c 校验的路径
    "log_level": "INFO",                     # <LOG_LEVEL>：仅过滤本脚本 stderr 日志
}
# c2_port 是唯一的非字符串配置字段；JSON 类型校验据此区分 int 与 str。
INT_FIELDS = {"c2_port"}

# 日志级别阈值表与当前运行时阈值（默认 INFO=1；配置合并成功后按 log_level 更新）。
LEVEL_RANK = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
g_log_rank = 1


class CardError(Exception):
    """受控异常：携带 D02 退出码 code(0-4)、错误短码 short_code 与单行 detail。

    输入：code 为 0-4 整数，short_code 取 D02 第 5.2 节 E_*，detail 为不含敏感值的说明。
    返回/失败：作为异常抛出后统一由 main() 捕获，记 fatal 日志并以 exc.code 退出。
    """
    def __init__(self, code, short_code, detail):
        # 先初始化父类异常信息，再保存结构化字段供 main 分支读取。
        super().__init__(detail)
        self.code = code
        self.short_code = short_code
        # detail 在进入日志前统一截断与单行化，防止意外换行破坏 JSON Lines 行边界。
        self.detail = " ".join(str(detail).split())[:240]


def utc_now():
    """生成 RFC 3339 UTC 毫秒时间戳（带 Z）。输入无；返回字符串；不抛业务异常。"""
    # datetime.now(timezone.utc) 带时区信息，isoformat 毫秒精度后把 +00:00 后缀换成 Z。
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def emit_log(level, event, rc, msg, err=None, duration_ms=None, byte_count=None):
    """按 D02 第 4 节写一行 JSON Lines 到 stderr。

    输入：level 为 DEBUG/INFO/WARN/ERROR，event 为点分事件名，rc 取 0-4，msg 为短句；
          err/duration_ms/byte_count 为可选字段（None 时省略该键，不写 null）。
    输出/失败分支：level 低于当前阈值直接返回；写 stderr 失败不抛异常、不改变主流程退出码。
    """
    # 低于当前配置级别的日志直接丢弃，避免 DEBUG 噪声干扰正常验收。
    if LEVEL_RANK.get(level, 1) < g_log_rank:
        return
    # 固定字段按 D02 顺序构造；session_id/task_id 无会话上下文，按约定写空字符串。
    obj = {
        "ts": utc_now(), "level": level, "component": COMPONENT, "event": event,
        "session_id": "", "task_id": "", "rc": int(rc),
        # msg 先截断为 256 字符再做 json.dumps 转义，保证 JSON 语法闭合且长度受限。
        "msg": str(msg)[:256],
    }
    # 可选字段仅在显式给出时出现，err 同样做单行截断，duration_ms 与 byte_count 非负化。
    if err is not None:
        obj["err"] = str(err)[:256]
    if duration_ms is not None:
        obj["duration_ms"] = max(0, int(duration_ms))
    if byte_count is not None:
        obj["bytes"] = max(0, int(byte_count))
    # 紧凑分隔符序列化为单行 JSON（ensure_ascii=False 保留中文可读性，UTF-8 输出由调用方环境保证）。
    line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    try:
        sys.stderr.write(line + "\n")
        sys.stderr.flush()
    except (OSError, ValueError):
        # stderr 已关闭或写入失败时静默返回，日志异常不掩盖原始配置或校验结果。
        pass
```

条件：见卡头前提；本段为 `render_haproxy.py` 首段（含 docstring 与全部标准库导入，无第三方包）；运行环境为 Python 3.11+，Linux/macOS 或 WSL 靶场终端均可运行。
检测/噪声：本段只定义函数与常量，导入时不写文件、不发网络包；`emit_log` 只向当前进程 `stderr` 写文本（若调用方 shell 用 `2>file` 重定向，文件创建行为由 shell 产生）；`session_id`/`task_id` 恒空串，不含凭据与私钥。

### 6. 严格 JSON 读取、命令行解析与四层配置合并

本段是 `render_haproxy.py` 的第 2/4 段，实现严格 JSON 读取（拒 BOM、重复键、非 UTF-8、超 1 MiB、已知字段类型错误）、`LabParser`（把 `argparse` 参数错误映射为 D02 `E_ARG` 退出 1，而非 argparse 默认的退出 2）以及四层合并 `merge_config`。显式指定 `--config` 而文件不存在返回 `E_ARG`(1)，默认 `./cskf.json` 不存在则跳过 JSON 层。

用途：读取并校验配置来源，按「命令行 > 环境变量 > JSON > 默认值」合成唯一配置字典。
```python
# render_haproxy.py 第 2/4 段：严格 JSON 读取、命令行解析与四层配置合并
class LabParser(argparse.ArgumentParser):
    """自定义 ArgumentParser：参数错误转 CardError(1, E_ARG)；--help 仍走默认 exit(0)。"""
    def error(self, message):
        # argparse 默认 exit(2) 会与 D02 的网络错误退出码 2 混淆，这里显式改为退出码 1。
        raise CardError(1, "E_ARG", "invalid CLI argument: " + message)


def no_dup_object(pairs):
    """object_pairs_hook：构造 JSON 对象并拒绝重复键；输入键值对列表，返回 dict，重复键抛 ValueError。"""
    obj = {}
    for key, val in pairs:
        # Python 默认 json.loads 后键覆盖不报错，D02 要求重复键按 E_JSON 拒绝，故在此主动检查。
        if key in obj:
            raise ValueError("duplicate key")
        obj[key] = val
    return obj


def reject_constant(_name):
    """parse_constant 回调：拒绝 NaN/Infinity 等非 RFC 8259 常量；输入常量名，恒抛 ValueError。"""
    raise ValueError("non-standard JSON constant")


def read_json_file(path, explicit):
    """读取严格校验 JSON，返回已知字段 dict（默认文件缺失返回空 dict）。
    失败：显式缺失 E_ARG(1)、权限 E_PERM(4)、语法/BOM/超 1 MiB E_JSON(3)、类型错 E_VERIFY(3)。
    """
    try:
        raw = Path(path).read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        # 显式 --config 或 CSKF_CONFIG 指定路径不存在是参数错误；默认 ./cskf.json 缺失则跳过文件层。
        if explicit:
            raise CardError(1, "E_ARG", "explicit config file not found")
        return {}
    except PermissionError:
        # 文件存在但当前用户无读权限，按 D02 归 E_PERM 退出 4。
        raise CardError(4, "E_PERM", "config file read permission denied")
    except OSError:
        # 其他文件系统错误（如路径过长）按参数路径问题归 E_ARG(1)，不回显完整路径细节以外的系统串。
        raise CardError(1, "E_ARG", "config file cannot be read")

    # 先查字节长度再解码：超过 1 MiB 直接拒，避免大文件占用内存。
    if len(raw) > MAX_CONFIG_BYTES:
        raise CardError(3, "E_JSON", "config file exceeds 1 MiB limit")
    # UTF-8 BOM 与空文本按 D02 规则判 E_JSON，不用 utf-8-sig 静默吞掉 BOM。
    if not raw or raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(3, "E_JSON", "empty config or UTF-8 BOM not allowed")
    try:
        text = raw.decode("utf-8", errors="strict")
        data = json.loads(text, object_pairs_hook=no_dup_object, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        # UnicodeDecodeError 是 ValueError 子类，故一并覆盖非 UTF-8、语法错、重复键、非标准常量与超深嵌套。
        raise CardError(3, "E_JSON", "invalid UTF-8/JSON syntax or duplicate key")

    # 顶层必须是 JSON 对象，数组、字符串或数字顶层一律拒绝。
    if not isinstance(data, dict):
        raise CardError(3, "E_JSON", "top-level JSON value must be an object")

    # 逐键核对类型：c2_port 必须为 int 且排除 bool（Python 中 bool 是 int 子类），其余字段必须为 str。
    for key, val in data.items():
        if key not in DEFAULTS:
            continue
        ok_type = isinstance(val, int) and not isinstance(val, bool) if key in INT_FIELDS else isinstance(val, str)
        if not ok_type:
            raise CardError(3, "E_VERIFY", "JSON field type mismatch: " + key)

    # 未知字段计数后记一条 WARN，不打印字段名与字段值，仅返回本脚本认识的键集合。
    unknown = sum(1 for k in data if k not in DEFAULTS)
    if unknown:
        emit_log("WARN", "config.unknown_field", 0, f"ignored {unknown} unknown JSON field(s)")
    return {k: data[k] for k in data if k in DEFAULTS}


def build_parser():
    """构造命令行解析器；输入无；返回 LabParser 实例；--help 由 argparse 打印并退出 0。"""
    parser = LabParser(prog="render_haproxy.py", description="Render and check HAProxy ACL redirector config (lab only)")
    # --config 单独指定 JSON 入口路径；其余带默认值的选项显式 default=None 以便区分「命令行未给」与「命令行给了值」。
    parser.add_argument("--config", default=None, help="path to cskf.json")
    for flag, dest, desc in [
        ("--c2-host", "c2_host", "backend host placeholder <C2_HOST>"),
        ("--c2-port", "c2_port", "backend port placeholder <C2_PORT> (decimal string parsed to int)"),
        ("--site-cert", "site_cert", "PEM bundle path placeholder <SITE_CERT>"),
        ("--allowed-sni", "allowed_sni", "allowed SNI placeholder <ALLOWED_SNI>"),
        ("--allowed-ua-token", "allowed_ua_token", "UA substring placeholder <ALLOWED_UA_TOKEN>"),
        ("--uri-prefix", "uri_prefix", "URI prefix placeholder <URI_PREFIX>"),
        ("--allowed-host", "allowed_host", "Host header placeholder <ALLOWED_HOST>"),
        ("--decoy-404", "decoy_404", "decoy HTML file placeholder <DECOY_404>"),
        ("--haproxy-cfg", "haproxy_cfg", "output config path <HAPROXY_CFG>"),
        ("--log-level", "log_level", "script stderr log level DEBUG/INFO/WARN/ERROR"),
    ]:
        # 所有可四层注入字段统一注册为同名 dest，默认值 None 交给 merge_config 逐层回退。
        parser.add_argument(flag, dest=dest, default=None, help=desc)
    # 脚本专有参数：模板路径、监听地址端口覆盖、haproxy 二进制名与三个行为开关。
    parser.add_argument("--template", default="./haproxy.cfg.in", help="HAProxy template path")
    parser.add_argument("--listen-bind", default="*:443", help="replace bind *:443 address:port part")
    parser.add_argument("--haproxy-bin", default="haproxy", help="haproxy executable name or path")
    parser.add_argument("--write-decoy", action="store_true", help="create default <DECOY_404> if missing")
    parser.add_argument("--no-check", action="store_true", help="write rendered config without running haproxy -c")
    parser.add_argument("--selftest", action="store_true", help="read-only merge/render check; no writes, no haproxy run")
    return parser


def merge_config(args):
    """执行四层合并并校验 log_level 返回最终配置 dict；输入 args，失败按 E_ARG/E_PERM/E_JSON/E_VERIFY 抛出。"""
    global g_log_rank
    # 解析配置入口路径：--config > CSKF_CONFIG > 默认 ./cskf.json；任一显式来源非空即标记 explicit=True。
    emit_log("INFO", "config.load", 0, "resolving config layers")
    env_cfg = os.environ.get("CSKF_CONFIG", "")
    explicit = bool(args.config or env_cfg)
    cfg_path = args.config or env_cfg or DEFAULT_CONFIG_PATH

    # 先读 JSON 层，再叠加环境变量层与命令行层，最后回落到 DEFAULTS（充当编译期默认宏层）。
    jdata = read_json_file(cfg_path, explicit)
    cfg = {}
    for key in DEFAULTS:
        # 第一层（低优先级）：模块 DEFAULTS；第二层：JSON 中存在的已知键（类型已在 read_json_file 核过）。
        val = jdata[key] if key in jdata else DEFAULTS[key]
        # 第三层：环境变量 CSKF_<字段名大写>（如 c2_host -> CSKF_C2_HOST）；空字符串视为未设置。
        env_val = os.environ.get("CSKF_" + key.upper())
        if env_val:
            val = env_val
        # 第四层（最高优先级）：命令行显式传值（None 表示未传；c2_port 在命令行中以字符串接收稍后统一转 int）。
        cli_val = getattr(args, key, None)
        if cli_val is not None:
            val = cli_val
        cfg[key] = val

    # c2_port 统一收敛为十进制 int：JSON 层已是 int，环境变量/命令行是 str，须拒绝浮点串、负数与布尔。
    if isinstance(cfg["c2_port"], bool):
        raise CardError(1, "E_ARG", "c2_port must be an integer")
    if isinstance(cfg["c2_port"], str):
        if not re.fullmatch(r"[0-9]{1,5}", cfg["c2_port"]):
            raise CardError(1, "E_ARG", "c2_port must be decimal digits 1..65535")
        cfg["c2_port"] = int(cfg["c2_port"])
    if not isinstance(cfg["c2_port"], int) or not (1 <= cfg["c2_port"] <= 65535):
        raise CardError(1, "E_ARG", "c2_port out of range 1..65535")

    # log_level 影响后续日志过滤：先校验枚举合法性并更新全局阈值，再打印 config.loaded。
    rank = LEVEL_RANK.get(cfg["log_level"], -1) if isinstance(cfg["log_level"], str) else -1
    if rank < 0:
        raise CardError(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR")
    g_log_rank = rank
    emit_log("INFO", "config.loaded", 0, f"config merged: log_level={cfg['log_level']} bind={args.listen_bind}")
    return cfg
```

条件：见卡头前提；本段紧接第 5 段，使用同一模块作用域的 `DEFAULTS`、`INT_FIELDS`、`CardError`、`emit_log` 与 `g_log_rank`；环境变量只读当前进程 `os.environ`，不写系统环境变量。
检测/噪声：只读 `cskf.json`（若存在）与进程环境变量，不写文件、不联网；`config.unknown_field` 只记未知字段个数，不泄露键名与值；参数错误统一走 `CardError` 到 `main` 输出单条 `fatal` 后退出。

### 7. 占位符格式/防注入校验与模板渲染

本段是 `render_haproxy.py` 的第 3/4 段，在写任何文件之前对合并后的取值做白名单格式校验，确保它们嵌入未加引号的 HAProxy 指令 token 时不会引入空格拆词、`#` 注释截断、`-` 标志注入或换行配置注入。随后检查模板必需指令（与清单行逐项对应）并替换 8 个尖括号占位符，确认渲染结果的非注释部分不再残留 `<NAME>` 占位符。

用途：保证模板替换的安全性、确定性与清单行指令完整性，失败时不产生半成品配置。
```python
# render_haproxy.py 第 3/4 段：占位符格式/防注入校验与模板渲染
# PLACEHOLDER_FIELDS：模板中真实出现的 8 个尖括号占位符到 cfg 字段名的映射。
# 注意 <HAPROXY_CFG> 是 haproxy -c -f 的命令行文件参数（输出路径），不是 haproxy.cfg.in 内部占位符。
PLACEHOLDER_FIELDS = {
    "SITE_CERT": "site_cert",
    "ALLOWED_SNI": "allowed_sni",
    "ALLOWED_UA_TOKEN": "allowed_ua_token",
    "URI_PREFIX": "uri_prefix",
    "ALLOWED_HOST": "allowed_host",
    "C2_HOST": "c2_host",
    "C2_PORT": "c2_port",
    "DECOY_404": "decoy_404",
}

# REQUIRED_SNIPPETS：清单行要求的指令骨架（在原始模板、未替换占位符时逐条核对）。
# 放在元组中做静态存在性断言，保证 --selftest 与正式渲染都不会把删改了核心规则的模板误判为成功。
REQUIRED_SNIPPETS = (
    "frontend fe_https",
    "bind *:443 ssl crt <SITE_CERT>",
    "mode http",
    "option httplog",
    "acl ok_sni ssl_fc_sni -i <ALLOWED_SNI>",
    "acl ok_ua hdr_sub(User-Agent) -i <ALLOWED_UA_TOKEN>",
    "acl ok_path path_beg <URI_PREFIX>",
    "acl ok_host hdr(host) -i <ALLOWED_HOST>",
    "use_backend be_c2 if ok_sni ok_ua ok_path ok_host",
    "default_backend be_decoy",
    "server c2 <C2_HOST>:<C2_PORT> check",
    "http-request return status 404 content-type text/html file <DECOY_404>",
    "timeout connect 3s",
    "timeout server 30s",
    "timeout client 60s",
)


def is_valid_domain(name):
    """判断字符串是否为合法 DNS 域名（大小写不限、无端口、无尾点）；返回 bool，不抛异常。"""
    # 总长 1-253；每段 label 1-63 字符、以字母数字起止、中间可含连字符；正则同时天然排除连续点。
    if not isinstance(name, str) or not (1 <= len(name) <= 253):
        return False
    label = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    return re.fullmatch(label + r"(?:\." + label + r")*", name) is not None


def validate_path_token(value, label):
    """校验写入未加引号 HAProxy 指令的文件路径 token；输入值与字段标签，非法抛 CardError(1, E_ARG)。

    拒绝空白（拆词）、#（HAProxy 行注释符）、引号/反斜杠（转义歧义）、花括号与尖括号（伪占位符）、控制字符。
    """
    if not isinstance(value, str) or not (1 <= len(value) <= 260):
        raise CardError(1, "E_ARG", label + " must be 1..260 chars")
    # 逐字符白名单：可打印 ASCII 且排除会改变 HAProxy 词法或注释边界的字符。
    for ch in value:
        if ord(ch) < 0x21 or ord(ch) > 0x7E or ch in '#"\'{}\\<>':
            raise CardError(1, "E_ARG", label + " contains whitespace or reserved config characters")


def validate_config(cfg, listen_bind):
    """校验合并后的全部配置与监听地址覆盖；输入 cfg dict 与 listen_bind 字符串，原地规范化域名小写。

    失败分支：所有格式、网段与枚举违规均抛 CardError(1, E_ARG)；URI 前缀不带尾斜杠时只发 WARN 不拒。
    """
    # SNI 与 Host：归一化为小写后按精确域名格式校验，避免大小写混写干扰日志比对。
    for key in ("allowed_sni", "allowed_host"):
        if not isinstance(cfg[key], str) or not is_valid_domain(cfg[key]):
            raise CardError(1, "E_ARG", key + " must be a valid DNS name without port")
        cfg[key] = cfg[key].lower()

    # URI 前缀：必须以 / 开头，限长 256，字符集不含 ? # 空格与引号，且不允许连续 //。
    uri = cfg["uri_prefix"]
    if (not isinstance(uri, str) or not (1 <= len(uri) <= 256)
            or not uri.startswith("/") or "//" in uri
            or not re.fullmatch(r"[A-Za-z0-9._~/-]+", uri)):
        raise CardError(1, "E_ARG", "uri_prefix invalid (must start with /, safe charset only)")
    # 尾斜杠提醒：path_beg 不带边界时 /api/v1 会连 /api/v10 一起放行。
    if not uri.endswith("/"):
        emit_log("WARN", "uri.prefix_boundary", 0, "uri_prefix lacks trailing slash; path_beg may overmatch")

    # UA 子串 token：1-128 字符，首字符必须字母或数字（杜绝被 HAProxy 解析成 -i/-m 等标志），不含空白与引号。
    token = cfg["allowed_ua_token"]
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/+:~=+-]{0,127}", token):
        raise CardError(1, "E_ARG", "allowed_ua_token must start with alnum and use safe ASCII subset")

    # 上游地址 <C2_HOST>：模板写法 <C2_HOST>:<C2_PORT> 未加方括号，故只接受 IPv4 字面量或 .test 结尾域名。
    # IPv4 字面量额外限定为回环或私网（is_private/is_loopback），并排除 0.0.0.0 等未指定地址，强制靶场边界。
    host = cfg["c2_host"]
    if not isinstance(host, str) or not host:
        raise CardError(1, "E_ARG", "c2_host must be non-empty IPv4 or .test name")
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.version != 4 or not (ip_obj.is_loopback or ip_obj.is_private) or ip_obj.is_unspecified:
            raise CardError(1, "E_ARG", "c2_host IPv4 must be loopback or RFC1918 private address")
    except ValueError:
        # 不是 IP 字面量时按域名处理：必须形如合法 DNS 名且以 .test 结尾，拒绝真实公网域名。
        if not is_valid_domain(host) or not host.lower().endswith(".test"):
            raise CardError(1, "E_ARG", "c2_host non-IP name must end with .test")

    # 三个文件路径类占位符统一走未加引号 token 校验（对应 crt <SITE_CERT> 与 file <DECOY_404>）。
    for pkey in ("site_cert", "decoy_404", "haproxy_cfg"):
        validate_path_token(cfg[pkey], pkey)

    # listen_bind 校验：允许 *:port 或 IPv4:port（如 127.0.0.1:443、127.0.0.1:8443），端口 1-65535。
    bhost, sep, bport = listen_bind.rpartition(":") if isinstance(listen_bind, str) else ("", "", "")
    if sep != ":" or not bport.isdigit() or not (1 <= int(bport) <= 65535):
        raise CardError(1, "E_ARG", "listen_bind must be host:port with port 1..65535")
    if bhost != "*":
        try:
            # 仅接受合法 IPv4 字面量作为绑定覆盖地址；IPv6 绑定请手工改配置并用 haproxy -c 验证。
            ipaddress.IPv4Address(bhost)
        except ValueError:
            raise CardError(1, "E_ARG", "listen_bind host must be * or IPv4 literal")


def render_template(text, cfg, listen_bind):
    """核对必需指令并替换全部占位符；输入模板文本与配置，返回渲染后字符串，不写磁盘。

    失败分支：模板缺清单行必需指令 E_VERIFY(3)；任一占位符在模板中不存在或替换后非注释行残留 <NAME> E_VERIFY(3)。
    """
    # 先在原始模板上逐条核对清单行指令，确保模板未被改坏且占位符位置符合预期。
    for snippet in REQUIRED_SNIPPETS:
        if snippet not in text:
            raise CardError(3, "E_VERIFY", "template missing required snippet: " + snippet)

    # 若用户传了非默认 --listen-bind，只替换一次 bind *:443 的地址端口部分，保留 ssl crt <SITE_CERT> 结构。
    if listen_bind != "*:443":
        text = text.replace("bind *:443 ssl crt", f"bind {listen_bind} ssl crt", 1)

    # 按 PLACEHOLDER_FIELDS 逐个替换 <NAME>；值已在 validate_config 中确认为安全 token，不会引入新行或注释。
    for ph_name, field_key in PLACEHOLDER_FIELDS.items():
        token = "<" + ph_name + ">"
        # 替换前确认模板确实引用过该占位符，防止字段漏配却被静默跳过。
        if token not in text:
            raise CardError(3, "E_VERIFY", "template does not use placeholder " + token)
        text = text.replace(token, str(cfg[field_key]))

    # 渲染后按行检查非注释部分（# 之前的代码段）是否仍有 <NAME> 形式残留，避免漏换占位符上线。
    for line in text.splitlines():
        code_part = line.split("#", 1)[0]
        if re.search(r"<[A-Z][A-Z0-9_]{1,63}>", code_part):
            raise CardError(3, "E_VERIFY", "unresolved placeholder remains in rendered config")
    return text
```

条件：见卡头前提；本段为纯内存字符串与格式处理，依赖第 5 段 `CardError`/`emit_log`；`c2_host` 的 IPv4 限定源于模板 `<C2_HOST>:<C2_PORT>` 未加 IPv6 方括号，若需 IPv6 上游应手工写成 `[::1]` 并自行验证。
检测/噪声：无独立系统行为，随渲染/自检主流程触发；`uri.prefix_boundary` 仅在 `uri_prefix` 不以 `/` 结尾时输出一次，提醒前缀边界误放行风险；所有拒绝分支都发生在写文件之前。

### 8. 文件读写、`haproxy -c` 子进程、自检入口与 `main`

本段是 `render_haproxy.py` 的第 4/4 段（也是最后一段）。它实现 UTF-8 模板读取、配置/诱饵文件写出（带权限与父目录缺失分支）、以 `shell=False` 列表参数运行 `haproxy -c -f <HAPROXY_CFG>`，以及串联 `--selftest` 与正式渲染流程的 `main()`。`main()` 统一捕获 `CardError` 写 `fatal` JSONL 并返回对应 `0–4` 退出码。

用途：把校验通过的渲染结果落成配置并调用 HAProxy 离线校验，或通过 `--selftest` 完成零写入自检。
```python
# render_haproxy.py 第 4/4 段：文件读写、haproxy -c 子进程调用、自检入口与 main
# DEFAULT_DECOY_HTML：仅在本卡 --write-decoy 且目标文件尚不存在时写入的最小静态测试页。
# 纯静态 ASCII HTML，无外链、无脚本、无真实组织信息；内容固定故响应字节数恒定，便于 404 观测比对。
DEFAULT_DECOY_HTML = (
    "<!DOCTYPE html>\n"
    "<html><head><meta charset=\"utf-8\"><title>404 Not Found</title></head>\n"
    "<body><h1>404 Not Found</h1><p>The requested page is not available.</p></body></html>\n"
)


def read_template(path):
    """读取 UTF-8 模板文件；输入路径，返回字符串；缺失 E_NOT_FOUND(1)、权限 E_PERM(4)、编码/BOM 问题 E_VERIFY(3)。"""
    try:
        raw = Path(path).read_bytes()
    except (FileNotFoundError, NotADirectoryError):
        # 模板是必需输入（HAProxy 配置不由脚本硬编码生成，保证与代码单元模板一致），缺失按退出码 1 处理。
        raise CardError(1, "E_NOT_FOUND", "template file not found (pass --template haproxy.cfg.in)")
    except PermissionError:
        raise CardError(4, "E_PERM", "template file read permission denied")
    except OSError:
        raise CardError(2, "E_INTERNAL", "template file read failed")

    # 模板首行是注释，但 UTF-8 BOM 仍属非预期字节，提前拒绝以防首条有效指令解析异常。
    if raw.startswith(b"\xef\xbb\xbf") or len(raw) > MAX_CONFIG_BYTES:
        raise CardError(3, "E_VERIFY", "template has BOM or exceeds 1 MiB")
    try:
        return raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise CardError(3, "E_VERIFY", "template is not valid UTF-8")


def write_text_file(path, content):
    """以 UTF-8 无 BOM、LF 换行写文本文件；输入路径与内容；权限错误 E_PERM(4)，父目录缺失 E_ARG(1)，其余 OSError E_INTERNAL(2)。"""
    try:
        Path(path).write_text(content, encoding="utf-8", newline="\n")
    except PermissionError:
        raise CardError(4, "E_PERM", "output file write permission denied")
    except FileNotFoundError:
        # 目标文件的父目录不存在时 FileNotFoundError 发生在 open 阶段，提示调用方先建目录。
        raise CardError(1, "E_ARG", "output parent directory does not exist")
    except OSError:
        raise CardError(2, "E_INTERNAL", "output file write failed")


def run_haproxy_check(binary, cfg_path):
    """执行清单行校验命令 haproxy -c -f <cfg_path>；输入二进制名与配置路径，无返回值，失败抛 CardError。

    失败分支：二进制不在 PATH E_NOT_FOUND(1)，执行权限不足 E_PERM(4)，15s 超时 E_TIMEOUT(2)，
    其他启动 OSError E_INTERNAL(2)，haproxy 返回非 0（配置/证书/诱饵文件无效）E_VERIFY(3)。
    """
    started = time.monotonic()
    try:
        # 使用参数列表而非字符串，显式 check=False 自读返回码、shell=False（默认）杜绝 shell 元字符注入。
        proc = subprocess.run(
            [binary, "-c", "-f", cfg_path],
            capture_output=True, text=True, timeout=CHECK_TIMEOUT_SEC, check=False,
        )
    except FileNotFoundError:
        raise CardError(1, "E_NOT_FOUND", "haproxy binary not found in PATH")
    except PermissionError:
        raise CardError(4, "E_PERM", "permission denied executing haproxy binary")
    except subprocess.TimeoutExpired:
        # haproxy -c 本应在毫秒级完成；超时说明环境异常或文件系统阻塞，按 D02 网络/超时类退出 2。
        raise CardError(2, "E_TIMEOUT", "haproxy -c timed out after 15s")
    except OSError:
        raise CardError(2, "E_INTERNAL", "failed to start haproxy -c process")

    # 计算子进程耗时（毫秒）供 duration_ms 字段使用；只记录非负整数。
    elapsed_ms = int((time.monotonic() - started) * 1000)
    if proc.returncode != 0:
        # 把 haproxy -c 诊断输出压缩为单行并只取末尾 180 字符，避免多行 stderr 破坏日志且防止过长。
        detail = " ".join((proc.stderr or proc.stdout or "").split())[-180:] or "unknown diagnostic"
        emit_log("ERROR", "haproxy.check_failed", 3, "haproxy -c rejected configuration", err="E_VERIFY: " + detail)
        raise CardError(3, "E_VERIFY", "haproxy -c failed; inspect haproxy.check_failed event")

    # 退出码 0 表示配置语法、crt 证书/私钥与 file 诱饵页加载全部通过；注意这不代表后端网络可达。
    emit_log("INFO", "haproxy.check_ok", 0, "haproxy -c -f passed", duration_ms=elapsed_ms)


def main(argv=None):
    """程序主入口；输入可选 argv 列表，返回退出码 0-4（main 本身 return，由文件尾 sys.exit 退出）。

    失败分支：CardError 按自带 code/short_code 输出 fatal；KeyboardInterrupt 退出 1；
    其余未预期 Exception 只记异常类名（不打印可能含路径内容的堆栈）并以 E_INTERNAL(2) 退出。
    """
    try:
        # 第 1 步：解析命令行（--help 在 argparse 内部以 SystemExit(0) 正常结束，不被下方 Exception 捕获）。
        args = build_parser().parse_args(argv)
        # 第 2 步：四层合并并做全部占位符安全校验（任何非法值在碰模板与写文件之前即被拒绝）。
        cfg = merge_config(args)
        validate_config(cfg, args.listen_bind)
        # 第 3 步：读入模板并先做内存渲染验证（required snippets 与残留占位符检查都在内存完成）。
        template_text = read_template(args.template)
        started = time.monotonic()
        rendered = render_template(template_text, cfg, args.listen_bind)
        elapsed_ms = int((time.monotonic() - started) * 1000)

        # --selftest 分支：只读自检，绝不写 haproxy.cfg/诱饵页，也不调用 haproxy 子进程或联网。
        if args.selftest:
            emit_log("INFO", "selftest.begin", 0, "running read-only config and template selftest")
            emit_log("INFO", "selftest.ok", 0, "selftest passed; no files written and haproxy not executed")
            print("selftest ok: frontend=fe_https acls=4 backend_c2=be_c2 backend_decoy=be_decoy "
                  "bind=" + args.listen_bind + " no_write=1 no_haproxy_exec=1")
            return 0

        # 正式渲染分支：若指定 --write-decoy 且诱饵文件不存在则写默认页；已存在则不覆盖用户自备诱饵。
        if args.write_decoy:
            if Path(cfg["decoy_404"]).exists():
                emit_log("INFO", "decoy.skipped", 0, "decoy file already exists; content kept unchanged")
            else:
                write_text_file(cfg["decoy_404"], DEFAULT_DECOY_HTML)
                emit_log("INFO", "decoy.written", 0, "default decoy html created", byte_count=len(DEFAULT_DECOY_HTML.encode("utf-8")))

        # 写出最终 <HAPROXY_CFG>，记 config.rendered（bytes 为 UTF-8 字节数而非字符数）。
        write_text_file(cfg["haproxy_cfg"], rendered)
        emit_log("INFO", "config.rendered", 0, "haproxy config rendered; all placeholders resolved",
                 duration_ms=elapsed_ms, byte_count=len(rendered.encode("utf-8")))

        # 默认执行 haproxy -c -f 校验；仅在显式传 --no-check（例如离线生成配置拷往别机）时跳过。
        if not args.no_check:
            run_haproxy_check(args.haproxy_bin, cfg["haproxy_cfg"])
        return 0
    except CardError as exc:
        # 受控错误统一在这里输出一条 fatal JSONL，rc 与进程退出码保持一致（0-4）。
        emit_log("ERROR", "fatal", exc.code, "aborted", err=exc.short_code + ": " + exc.detail)
        return exc.code
    except KeyboardInterrupt:
        # 用户在终端 Ctrl+C 中断时不打 Python traceback，按参数/操作取消语义退出 1。
        emit_log("WARN", "fatal", 1, "interrupted by operator", err="E_ARG: keyboard interrupt")
        return 1
    except Exception as exc:
        # 兜底未预期异常只暴露类型名（如 OSError、MemoryError），避免异常消息意外带出敏感上下文。
        emit_log("ERROR", "fatal", 2, "unexpected internal error", err="E_INTERNAL: " + type(exc).__name__)
        return 2


# 以脚本方式执行时进入 main；被 import 时不执行（本卡无需作为模块导入，但保留标准入口结构便于 py_compile 检查）。
if __name__ == "__main__":
    sys.exit(main())
```

条件：见卡头前提；本段紧接第 7 段拼合即得完整 `render_haproxy.py`，可用 `python3 -m py_compile render_haproxy.py` 检查语法（注意 `py_compile` 会生成 `__pycache__` 目录，验收后按清理节删除）；正式渲染前请确认当前工作目录可写（或把 `--haproxy-cfg` 指到可写临时目录）。
检测/噪声：`--selftest` 不创建任何文件也不启动子进程；正式运行会创建/覆盖 `<HAPROXY_CFG>`（Linux 文件写入可由 auditd 监控），并短暂启动子进程 `haproxy -c -f ...`（Sysmon for Linux 或审计 execve 可见 `haproxy` 命令行参数，其中只有配置文件路径，不含私钥或凭据）；`haproxy -c` 自身不监听端口、不连后端。

## 预期行为与失败分支

先明确「上游 200」的准确含义：HAProxy 的 `be_c2` 是反向代理，**客户端拿到的状态码由上游 `<C2_HOST>:<C2_PORT>` 实际返回决定**，HAProxy 本身不硬编码 200。当上游是健康且对请求路径返回 200 的测试服务（如本卡自检流程中的本机测试 HTTP 服务）时，四项 ACL 同时命中表现为上游 200；若上游对该路径自身返回 404/401 等，客户端同样收到上游的状态码。区分「上游应答」与「重定向器诱饵回退」不能只看客户端状态码，必须看 HAProxy 日志的 `b/%s`（`be_c2/c2` 对 `be_decoy/<NOSRV>`）与 `bytes`/`Tc` 字段。

| 情况 | 程序与流量行为 | 退出码 / 客户端状态码 | 短码或日志特征 |
| --- | --- | --- | --- |
| `render_haproxy.py --selftest` | 完成四层合并与占位符校验、模板必需指令核对与内存替换；不写任何文件、不运行 `haproxy`、不联网；stdout 打印 `selftest ok: ...` | 脚本退出 `0` | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常渲染并校验（默认流程） | 写出 `<HAPROXY_CFG>`（加 `--write-decoy` 时补建缺失的 `<DECOY_404>`），调用 `haproxy -c -f <HAPROXY_CFG>` 返回 0 | 脚本退出 `0` | `E_OK`（`config.rendered`、`haproxy.check_ok`） |
| 前台启动后，四项 ACL 全部命中且上游健康并返回 200 | 请求被路由到 `be_c2`，经 `server c2` 明文 HTTP 发到 `<C2_HOST>:<C2_PORT>`，上游响应原样回给客户端 | 客户端 HTTP `200`（上游给定） | `sni`/`host` 匹配，`ua` 含 token，`path` 以 `<URI_PREFIX>` 开头，`b=be_c2`、`s=c2`、`st=200`、`Tc>=0` |
| SNI 不匹配、客户端未发 SNI（IP 直连/`-noservername`） | `ok_sni` 为假，进 `be_decoy`，本地 `http-request return` 回放 `<DECOY_404>`，不建任何上游连接 | 客户端 HTTP `404` | `b=be_decoy`、`s=<NOSRV>`、`st=404`、`sni=""` 或为非白名单值、`bytes` 恒等于诱饵页长度 |
| UA 不含 `<ALLOWED_UA_TOKEN>`（如默认 `curl/8.x` 或浏览器普通 UA 不含该子串） | `ok_ua` 为假 → `be_decoy` 本地 404 | 客户端 HTTP `404` | `b=be_decoy`、`s=<NOSRV>`、`st=404`，`ua` 记录实际请求 UA |
| 路径不以 `<URI_PREFIX>` 开头，或大小写不同（如 `/API/V1/`） | `path_beg` 未加 `-i` 区分大小写，`ok_path` 为假 → `be_decoy` | 客户端 HTTP `404` | `b=be_decoy`、`s=<NOSRV>`、`st=404`，`path` 与允许前缀不符 |
| Host 头不匹配 `<ALLOWED_HOST>` 或带意外 `:端口`（默认四项 AND 配置） | `ok_host` 为假 → `be_decoy`；若改用段 3 变体 A（仅三项 `if ok_sni ok_ua ok_path`），则 Host 不影响放行 | 默认 `404`；变体 A 下可 `200` | 默认 `b=be_decoy`；变体 A 下 `host` 可与 `sni` 不同但仍记 `b=be_c2` |
| 同一 TLS 连接（keep-alive / HTTP/2）先发命中请求再发不命中请求 | `use_backend` 按请求评估：前一请求进 `be_c2`，后一请求进 `be_decoy` | 依次 `200` 后 `404`（按上游/诱饵分别计） | 同一客户端 IP/端口的相邻日志行 `b` 字段不同 |
| `be_c2` 上游端口可达但协议错配（上游只讲 HTTPS，而 `server` 未加 `ssl`） | HAProxy 向 TLS 端口发明文 HTTP，连接被重置或上游回非 HTTP 响应 | 客户端 HTTP `502`（常见，非绝对固定，视上游行为也可能超时 504） | `b=be_c2`、`s=c2`、`st=502`（或 `504`）；**不会自动改走 `be_decoy`** |
| `check` 连续失败使 `server c2` 被标为 DOWN（或后端拒绝连接/3s 建连超时） | `be_c2` 无可用服务器或建连失败；后端本身持续收到失败探测 | 客户端 HTTP `503`（建连/服务不可用阶段） | `b=be_c2`、无可用服务器时 `s=<NOSRV>`，`st=503`；**仍不走 `default_backend`** |
| 上游处理空闲时间超过 `timeout server 30s` | HAProxy 主动断开与上游等待并终止响应 | 客户端 HTTP `504` | `st=504`，`term` 终止码体现服务端超时（如 `sH`/`sT` 相关状态，以实机版本为准） |
| 客户端空闲超过 `timeout client 60s` 或未发完请求头 | HAProxy 关闭客户端侧连接；已发出的慢请求按客户端阶段超时处理 | 客户端连接被关闭（未必有 HTTP 状态行） | 连接终止记录，`term` 字段反映客户端超时；不一定有 `st=200/404` 正常响应行 |
| `<SITE_CERT>` SAN 不含客户端 SNI、证书过期或自签不被客户端信任 | TLS 握手/证书校验在 HTTP 请求发出前失败，请求根本进不了 ACL | 客户端 TLS/curl 证书错误（如 curl `60` 或 `51`），无 HTTP 状态码 | HAProxy 访问日志中**没有**对应 httplog 行（或连接在握手层关闭），应在客户端与 HAProxy error log 查看 TLS 原因 |
| 绑定 443 权限不足（普通用户无 `CAP_NET_BIND_SERVICE`）或 443 已被占用 | `haproxy -c` 通过（`-c` 不 bind 端口），但正式启动时报 bind 权限或地址占用错误退出 | HAProxy 启动进程非 0 退出（非脚本退出码） | 终端/stderr 报 `bind` 失败、`Permission denied` 或 `Address already in use`；改用 `--listen-bind 127.0.0.1:8443` 或释放端口 |
| 直接修改磁盘上的 `<DECOY_404>` 但未 reload/restart HAProxy | 运行中进程继续回放启动时已读入内存的旧正文 | 客户端仍为旧诱饵 `404` 与旧字节数 | `bytes` 不变；重新执行 `haproxy -c` 并 reload/重启后新正文才生效 |
| 未知参数/参数缺值、显式 `--config` 不存在、`c2_port` 越界或 `c2_host` 为公网 IP、token 含空白或首字符 `-`、路径含 `#`/空白 | 配置合并或格式校验阶段拒绝，不写文件、不调用 `haproxy` | 脚本退出 `1` | `E_ARG` / `E_NOT_FOUND`（`fatal` 日志 `err` 前缀对应短码） |
| JSON 语法错/BOM/非 UTF-8/重复键/顶层非对象/超 1 MiB | 文件层读取拒绝，退出前不写任何输出文件 | 脚本退出 `3` | `E_JSON`（`fatal`） |
| JSON 已知字段类型不符、模板缺必需指令/占位符或渲染后残留 `<NAME>`、`haproxy -c` 返回非 0（含 `<DECOY_404>` 不可读、`<SITE_CERT>` PEM 无效） | 类型/模板/`haproxy -c` 校验失败；`haproxy -c` 非 0 时 `<HAPROXY_CFG>` 已写出但未通过验证，不得启动 | 脚本退出 `3` | `E_VERIFY`（`fatal`；`haproxy -c` 失败另见前置的 `haproxy.check_failed`） |
| `haproxy -c` 超过 15 秒未返回 / `haproxy` 二进制不在 PATH / 输出文件写入被拒或父目录不存在 | 子进程超时被 `subprocess.run` 终止并抛 `TimeoutExpired`；其余按对应分支中断 | 脚本退出 `2`（超时/内部 OS 错）/ `1`（二进制不存在、父目录缺）/ `4`（权限被拒） | `E_TIMEOUT`/`E_INTERNAL` / `E_NOT_FOUND`/`E_ARG` / `E_PERM` |

## 对应检测观测

以下观测点按库内 [检测映射：C2 流量与协议特征](../../C2流量与协议特征/检测映射.md) 第 1、2.2、2.3、2.5、3.2–3.4、4 节、[上游原文 JA4 README](../../C2流量与协议特征/上游原文/ja4/README.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理。本卡证据状态为 `文档核对`，未在实机采集 HAProxy 日志、Sysmon 事件或 Zeek 记录；下面给出的匹配条件为可迁移的判据描述，具体 SIEM/Sigma/Suricata/Zeek 成品规则名与告警阈值**写卡时回填**，不编造未入库规则名。

- **HAProxy 访问日志的四类核心判据（本机日志侧，信息最完整）**：模板自定义 `log-format` 每行含 `sni`、`host`、`ua`、`path`、`st`、`b/%s`、`bytes`、`t=%Tw/%Tc/%Tt`、`term=%tsc`。① 白名单放行行：`b="be_c2"`、`s="c2"`、`st=200`、`ua` 包含 `CSKF-LabAgent/1.0`、`path` 以 `/api/v1/` 开头；② 重定向器回退行：`b="be_decoy"`、`s="<NOSRV>"`、`st=404`、`bytes` 在跨请求间恒定（诱饵文件长度）、`Tc` 为 `-1`（未发生上游建连）；③ 上游故障行：`b="be_c2"` 但 `st` 为 `502/503/504`——与回退 404 严格区分，说明客户端「通过了 ACL 白名单」却在上游环节失败；④ 探测扫描特征：同一源 IP（`%ci`）在短时间内访问大量互不相同的 `path`（如 `/robots.txt`、`/.git/config`、`/admin` 等，仅作防守扫描形态举例）且全部落 `b="be_decoy"` 返回同字节数 404，同时夹杂偶发的白名单组合请求。误报条件：若同一入口还服务正常浏览，普通访客访问非白名单静态页同样产生 404，故应结合 UA 聚类、`path` 序列与白名单命中前后的时间相关性降噪，不能单凭「404 多」告警。
- **上游自身的 404 与重定向器诱饵 404 区分**：清单行与防守方常把「非白名单返回 404」当作拦截证据，但若上游应用本身对未知路径也回 404，客户端状态码无法区分两者。本卡配置下最可靠的本机判据是 HAProxy 日志中的服务器字段（`s=<NOSRV>` 本地短路 vs `s="c2"` 经过上游）、`bytes` 是否恒等于 `<DECOY_404>` 长度，以及 `Tc`（上游 TCP 建连耗时）是否有效。此外，HAProxy `http-request return` 生成的本地响应不会携带上游应用的 `Server`、`Set-Cookie` 等业务响应头，而反代 `be_c2` 会透传上游响应头——响应头集合与正文哈希差异也是网络侧识别「诱饵回退边界」的稳定特征。
- **SNI、Host、UA、路径不一致与可观测层级差异**：外部被动抓包/Zeek 在 TLS 未解密侧只能看到 ClientHello 的 SNI（`ssl.log` 的 `server_name`）、证书链与 `ja3`/`ja4` 字段，**看不到加密后的 HTTP `Host`、UA 与 `path`**（链接 [检测映射](../../C2流量与协议特征/检测映射.md) §2.2、§2.5 的 `uid` 关联口径需注意可见性前提：Zeek `http.log` 只有流量未加密、SSL 中间代理解密或拿到会话密钥时才有记录）。因此「SNI 与 Host 不一致」在库内 [域前置 Host 与 SNI 分离](../transport/域前置Host与SNI分离.md) 中主要指能在解密点（自建前置代理日志、HAProxy 日志或终端本地代理遥测）观测到的场景：在本卡默认四项 AND 下，`sni` 或 `host` 任一不等于允许值都会落 404；若 `<ALLOWED_HOST>` 被有意配置为与 `<ALLOWED_SNI>` 不同的第二个 `.test` 域名并做变体放行，日志中出现 `sni="edge.lab.test"` 与 `host` 为另一值却仍 `st=200`，恰好展示了「SNI 白名单与 Host 白名单解耦」的配置后果。另外，客户端 DNS 查询名（Zeek `dns.log` 或 Sysmon 22 的 `QueryName`）与 `ssl.log.server_name` 不一致、或直连 IP 不带 SNI（JA4 a 段的 `i` 标志，见库内映射 §2.3）也是入口侧常见线索；正常 CDN/共享主机同样存在证书与 SNI 差异，须结合资产白名单降噪。
- **上游健康检查频率与「零客户端也存在的固定心跳」**：`server c2 <C2_HOST>:<C2_PORT> check` 默认做 TCP connect 探测，未设 `inter` 时按默认检查间隔（约 1s 量级）运行。在 Zeek `conn.log`、NetFlow/sFlow 或主机 `ss -tn` 连续采样中表现为：源 IP 固定为重定向器、目的固定为 `<C2_HOST>:<C2_PORT>`、间隔稳定、每次连接存活极短且无应用层载荷（`orig_bytes`/`resp_bytes` 为 0 或极小、Zeek `service` 常为空）。即便前端访问日志里 100% 都是 `be_decoy` 404、`be_c2` 没有任何真实请求，这条重定向器到上游的周期性 TCP 连接仍持续存在——这是区分「条件重定向器/负载均衡」与普通静态 Web 服务器的重要机器侧信号。误报条件：正常负载均衡、反向代理与监控系统都做健康检查，单看周期连接不能判定恶意，应与「后端同时只接受少数固定来源 IP 的完整请求」及 TLS/HTTP 行为联合判断。
- **源 IP 收敛与代理连接特征（后端视角）**：所有经 `be_c2` 到达上游的 HTTP 请求，TCP 源地址都是 HAProxy 所在主机；本卡未开 `option forwardfor`，上游默认也收不到可信的 `X-Forwarded-For` 头。因此后端日志里原本应分散的真实客户端被压缩为单一重定向器 IP（或少量几台重定向器 IP），而请求 UA、路径与到达节奏仍反映原始客户端行为（例如多个不同 UA 的客户端从同一源 IP 毫秒级交错请求、同一源 IP 的 TLS 上游指纹却只有一个）。同时 `be_c2` 默认向上游发明文 HTTP，在上游链路抓包侧可直接看到完整 URI（含 query）与 UA；若给 `server` 加上游 `ssl`，上游看到的 ClientHello 指纹属于 HAProxy/OpenSSL 而非原始客户端，形成「客户端 TLS 指纹止于重定向器、上游另起一段 TLS」的断层。
- **TLS 指纹（JA3/JA4/JA4S）**：客户端到 HAProxy 这段，JA3/JA4 由客户端自身 TLS 栈决定（curl、浏览器或自定义客户端各自不同）；自定义非浏览器客户端若同时使用 `CSKF-LabAgent/1.0` 这类少见 UA 与固定 JA3/JA4，防守侧可在解密前的镜像点用 JA3/JA4 聚类，并与解密后（HAProxy 日志）的 UA 做时间/源 IP 关联。注意 [检测映射](../../C2流量与协议特征/检测映射.md) §2.3 强调的原则：JA3/JA4 命中只说明握手参数组合一致，不能单独证明是某一工具。HAProxy 服务端一侧受 `ssl-default-bind-options ssl-min-ver TLSv1.2` 与 `ssl-default-bind-ciphers` 影响，其 ServerHello 套件选择与扩展顺序（服务端 TLS 指纹，如 JA4S）与未调优的默认 HAProxy 不同，可作为辅助环境画像，不宜单独作定性判据。
- **Sysmon、主机进程与配置面观测**：在客户端所在 Windows 主机上，对 `<ALLOWED_SNI>` 的访问可见 Sysmon 22（`DnsQuery`：`QueryName`、`QueryResults`、`Image`；使用 `--resolve` 或缓存命中时可能不触发新 DNS 查询）与 Sysmon 3（`NetworkConnect`：`DestinationIp` 为重定向器 IP、`DestinationPort` 为 443；该事件默认禁用需按需开启），客户端看不到后端 `<C2_HOST>`。在运行 HAProxy 的 Linux 主机上，`haproxy -c -f` 与 `haproxy -db -f` 进程的命令行参数（auditd `execve`、Sysmon for Linux 进程创建事件）、443 监听 socket 的建立、配置文件与 PEM 私钥文件的读取（auditd `openat`/`open` 规则）均可留痕。配置文件里存在 `ssl_fc_sni`、`hdr_sub(User-Agent)`、`use_backend`、`default_backend` 与 `http-request return status 404` 的组合文本，本身也是主机取证中识别「带白名单回退的条件重定向器」的静态线索（与库内映射 §3.1 配置文本特征方向一致）。
- **ATT&CK 回填**：按清单行回填 `T1090.004`（Proxy: Domain Fronting，<https://attack.mitre.org/techniques/T1090.004/>）与 `T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071.001/>）。补充口径说明：`T1071.001` 对应本卡全程以 HTTP/HTTPS Web 协议承载与过滤；`T1090.004` 在「借助前置层/共享入口域名隐藏真实后端、或利用 Host 与 SNI 分离回源」时贴合，而本卡仅用单一自有域名做纯转发回退的形态在 ATT&CK 代理分类中也接近 `T1090.002`（Proxy: External Proxy）的通用转发语义——判读时以实际是否借前置域隐藏源站为准，清单要求的 `T1090.004`、`T1071.001` 已原样保留。本卡专属检测规则条目、Sigma/YARA/Zeek 成品规则名与阈值**写卡时回填**。

## 清理与回滚

- **停止本实验 HAProxy 进程**：前台 `haproxy -db -f ...` 运行时用终端 `Ctrl+C` 停止；若用 systemd 托管自建测试单元，执行 `systemctl stop <自建单元名>` 停止。用 `ps -ef | grep '[h]aproxy'` 与 `ss -ltn` 复验 443（或 `--listen-bind` 指定的端口）已不再由本实验 HAProxy 监听；只结束已核实命令行属于本实验配置路径的 HAProxy 进程，不要批量 `killall haproxy` 误停同机其他授权业务。
- **停止上游测试服务**：结束自检流程中启动的 `python3 -m http.server 8443 --bind 127.0.0.1` 等自建明文 HTTP 测试进程，删除其测试网页临时目录；复验对应 `<C2_PORT>` 不再有测试监听。若接的是 D04 测试服务端而非临时 `http.server`，按该服务端自身停止步骤关闭。
- **配置覆盖回滚与复验**：若实验前机器上已有同名 `haproxy.cfg` 或其他配置被替换，用实验前备份恢复（备份应放在不入库的临时目录，如 `cp -a <HAPROXY_CFG> /tmp/lab-haproxy.cfg.bak`），恢复后执行 `haproxy -c -f <恢复后的配置>` 确认通过；若 reload 了系统 HAProxy 实例，按原管理方式恢复运行参数并确认业务监听与配置一致。本卡推荐在独立临时目录运行独立实例，避免触碰系统 `/etc/haproxy/` 原配置。
- **删除临时配置、证书与私钥**：在实验临时目录中删除渲染生成的 `haproxy.cfg`（`<HAPROXY_CFG>`）、`cskf.json`（或你使用的 `<CONFIG_FILE>`）、诱饵页 `decoy_404.html`（`<DECOY_404>`）、自签证书与私钥（`site.pem`、`cert.pem`、`key.pem` 或 `./certs/` 下测试文件）、重定向保存的 `stderr` JSONL 日志文件与 HAProxy 访问日志收集副本，以及语法检查产生的 `__pycache__/` 或 `.pyc`。只删除本实验创建的临时文件，保留仓库中的本卡 Markdown；不保留含私钥的 PEM bundle。
- **hosts、DNS 缓存与防火墙/端口映射恢复**：卡内自检默认用 `curl --resolve` 指定解析、不改系统 hosts，因此一般无需清 hosts；若你额外向 Linux `/etc/hosts` 添加了 `edge.lab.test` 临时映射，删除对应行并确认无残留。若临时添加了 iptables/nftables 放行规则或容器端口映射（`docker run -p 443:443` 等），按创建规则的反向命令或停止并删除自建临时容器予以移除，不要清空宿主机整张防火墙表。
- **清除临时环境变量**：在当前实验 shell 中执行 `unset CSKF_C2_HOST CSKF_C2_PORT CSKF_SITE_CERT CSKF_ALLOWED_SNI CSKF_ALLOWED_UA_TOKEN CSKF_URI_PREFIX CSKF_ALLOWED_HOST CSKF_DECOY_404 CSKF_HAPROXY_CFG CSKF_CONFIG CSKF_LOG_LEVEL`；新开子 shell 用 `env | grep '^CSKF_'` 复验上述变量不再存在（若同机并行做其他 CSKF 实验，逐个按名核对，不一刀切清掉他人会话变量——环境变量本就仅当前 shell 及其子进程可见，退出该 shell 即全部消失）。
- **测试证书信任回滚**：卡内自签测试证书默认只以 `curl -k` 或指定 `--cacert` 在命令行临时使用，未写入系统根信任库；如果你额外把测试 CA 导入了系统或浏览器信任库，须按导入时的对应方式删除该测试根证书（Linux `update-ca-certificates` 前移除自放目录中的测试 CRT 副本；浏览器证书管理器中删除明确标识的测试项），复验信任列表恢复到实验前状态。
- **若临时开启过主机审计/ETW/Sysmon 增强采集**：按 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 停掉自建采集会话并恢复测试前配置，删除实验期临时采集副本；复验审计规则/采集配置清单与实验前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头 7 字段、「代码单元」分段排布与收尾四节、写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：直接陈述事实的写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：第 2 节 `<C2_HOST>`/`<C2_PORT>`/`<CONFIG_FILE>`/`<LOG_LEVEL>` 定义、第 3 节四层配置合并、第 4 节 JSON Lines 字段与脱敏、第 5 节退出码 0–4 与错误短码、第 7 节分段注释与交付检查、第 8 节 HAProxy（2.8+）/OpenSSL/Python 版本基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-98 需求行（`HAProxy条件转发与回退.md` 调用链、前提占位符与检测观测）与代码卡完成标准（本次按任务要求只写卡文件，未修改清单与 README）。
- [协议与帧格式约定](../协议与帧格式约定.md)（D03）、[API 契约](../server/API契约.md)（D04）：后端业务信封、接口与上游状态码边界背景，本卡只做 HTTP 层转发不解析信封。
- [重定向器过滤与转发（nginx/iptables）](../redirector/nginx与iptables规则.md)：同主题 nginx/iptables 重定向实现，用于对照四层 DNAT 与七层 TLS 终结 ACL 的观测差异。
- [域前置 Host 与 SNI 分离客户端](../transport/域前置Host与SNI分离.md)、[自签测试 CA 与校验](../transport/自签测试CA与校验.md)：SNI/Host 分离概念、测试证书与 SAN 核对口径、客户端验证写法参照。
- [检测映射：C2 流量与协议特征](../../C2流量与协议特征/检测映射.md)（§1、§2.2、§2.3、§2.5、§3.1–3.4、§4）、[上游原文 JA4 README](../../C2流量与协议特征/上游原文/ja4/README.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[来源说明：C2 流量与协议特征](../../../../参考资料/来源说明/红队与对抗/C2流量与协议特征.md)：检测观测字段、误报边界、清理审计与出处许可信息，均未复制其正文。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 / 核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| HAProxy Configuration Manual 2.8（LTS） | HAProxy 项目 | <https://docs.haproxy.org/2.8/configuration.html> | 2.8 LTS 分支；核对 `acl`/`use_backend`/`default_backend` 与 AND/OR、`ssl_fc_sni`、`-i` 与默认 `str` 匹配、`hdr_sub`（`sub` 默认匹配）、`path_beg`（`beg` 默认匹配，`path` 不含 query）、`hdr(host)`、`http-request return status ... content-type ... file`、`server ... check` 与默认 `inter`、`timeout connect/server/client`、`option httplog` 与 `log-format`（`%[...]` 样本取法与 `+Q` 标志）、`log stdout format raw local0`、`haproxy -c -f` | HAProxy 官方文档版权归项目/作者所有，仅引用配置语法事实，未复制正文 |
| HAProxy Configuration Manual 3.0 | HAProxy 项目 | <https://docs.haproxy.org/3.0/configuration.html> | 3.0 分支同项指令核对，确认上述 ACL/路由/本地 return 语法在 3.0+ 保持兼容 | 同上 |
| HAProxy 官网与发行维护信息 | HAProxy 项目 | <https://www.haproxy.org/> | D02 第 8 节登记：基线 2.8+，2026-12-22 核对官方维护线含 2.8.34（关键修复维护至 2028-Q2）、3.2.29 LTS、3.4.10 LTS | 软件许可与官网内容归原发布方所有 |
| OpenSSL 官方文档与源码发布页 | OpenSSL Project | <https://www.openssl.org/> | OpenSSL 3.x `openssl req -x509 -newkey ... -addext subjectAltName=...` 自签测试证书生成与 PEM 拼接用法；3.x 许可 Apache-2.0 | Apache License 2.0（软件） |
| RFC 9110（HTTP Semantics）、RFC 6066（TLS Server Name Indication）、RFC 8259（JSON）、RFC 2606（Reserved Top Level DNS Names） | IETF | <https://www.rfc-editor.org/rfc/rfc9110.html> ；<https://www.rfc-editor.org/rfc/rfc6066.html> ；<https://www.rfc-editor.org/rfc/rfc8259.html> ；<https://www.rfc-editor.org/rfc/rfc2606.html> | HTTP 状态码 200/404/502/503/504 与 `Host`/`User-Agent` 语义、TLS `server_name` 扩展、JSON 语法约束、`.test` 保留域名用途 | IETF Trust / RFC Editor 版权条款 |
| MITRE ATT&CK：T1090.004 Proxy: Domain Fronting；T1071.001 Application Layer Protocol: Web Protocols（另参考 T1090.002 External Proxy） | The MITRE Corporation | <https://attack.mitre.org/techniques/T1090.004/> ；<https://attack.mitre.org/techniques/T1071.001/> ；<https://attack.mitre.org/techniques/T1090.002/> | 攻击技术编号与名称、代理回退与 Web 协议分类口径 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 HAProxy 配置模板（`haproxy.cfg.in`）及 Python 3.11+ 脚本（`render_haproxy.py`）均为项目原创内容（项目补写），采用 MIT 许可。文中引用的 HAProxy、OpenSSL、Python、RFC 与 MITRE ATT&CK 的名称、编号、指令语法事实与 URL 归各自发布方所有，仅作出处标注，未复制其源码或文档正文；HAProxy 软件、OpenSSL（Apache-2.0）与 Python 的运行使用遵守各自原许可。

本卡不包含真实 C2 地址、真实域名、公网 IP、真实凭据、令牌或私钥；示例中的 `edge.lab.test`、`127.0.0.1`、`CSKF-LabAgent/1.0` 与 JSONL 时间戳均为隔离靶场示意值。证据状态为 `文档核对`：内容按上述官方手册与库内规范静态核对撰写，未在本机执行 `haproxy -c`、绑定 443 端口或采集运行期日志/流量，实际部署前须在自有隔离靶场按「构建：」「校验：」与自检流程复验。

取得日期：2026-12-23。



