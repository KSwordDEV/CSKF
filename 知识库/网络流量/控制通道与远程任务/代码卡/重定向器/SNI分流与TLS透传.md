# nginx stream ssl_preread SNI 分流与 TLS 透传配置（R-C2X-97）
语言/运行时：nginx 配置（`nginx.conf`，含 `stream` 块） ｜ 平台与架构：Linux x86_64（IPv4；IPv6 说明见正文与注释） ｜ 依赖与版本：nginx 1.24+（D02 基线 1.26+；需编入 `ngx_stream_module`、`ngx_stream_ssl_preread_module`、`ngx_stream_map_module`、`ngx_stream_upstream_module`、`ngx_stream_log_module`、`ngx_stream_proxy_module`；核对时官方 stable 1.30.9 / mainline 1.31.11）、`nginx -t`、OpenSSL 3.x（仅靶场测试证书）、`curl` 8.x（自检）、`jq` 1.7+（JSONL 校验） ｜ 前提与权限：仅已授权隔离靶场或自有主机；Linux root 或 `CAP_NET_BIND_SERVICE` 绑定 `<LISTEN_PORT>`（默认 443）；自有域名与测试证书；C2 与诱饵后端均为自建测试 TLS 服务 ｜ 动作：`stream` 内用 `map $ssl_preread_server_name $backend` 把 `<ALLOWED_SNI>` 映射到 `<C2_UPSTREAM>` 所属 `upstream` 组，把 `<DECOY_SNI>` 与 `default` 映射到 `<DECOY_UPSTREAM>` 所属 `upstream` 组；`server { listen <LISTEN_PORT>; ssl_preread on; proxy_pass $backend; proxy_connect_timeout 3s; proxy_timeout 10m; }`；后端用 `upstream` 定义，变量含主机名时补 `resolver`；全程不终止 TLS，只预读 ClientHello 的 SNI，未命中透传到诱饵；`nginx -t` 校验 ｜ 占位符：`<LISTEN_PORT>`、`<ALLOWED_SNI>`、`<C2_UPSTREAM>`、`<DECOY_SNI>`、`<DECOY_UPSTREAM>`、`<DNS_SERVER>`、`<LOG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-97 的完整可校验 nginx 配置模板，源文件保存为 `nginx.conf` 模板（UTF-8 无 BOM，渲染后由 `nginx -t` 检查）。它供防守方与学习者在**已授权隔离靶场**复现四层 SNI 分流与 TLS 透传：客户端连接重定向器的 `<LISTEN_PORT>` 并发送 ClientHello，nginx 通过 `ssl_preread on` 只读取 ClientHello 中的 SNI 与协议信息，再用 `map $ssl_preread_server_name $backend` 查找上游组。只有 SNI 精确等于 `<ALLOWED_SNI>` 时才转发到 `<C2_UPSTREAM>`；SNI 为 `<DECOY_SNI>`、未知名称、空值或非 TLS 连接一律转发到 `<DECOY_UPSTREAM>`。

重定向器全程不终止 TLS：配置中没有任何 `ssl_certificate`、`ssl_certificate_key` 或 HTTP 虚拟主机，客户端与后端直接完成 TLS 握手，重定向器只转发加密后的 TCP 字节流。这样做的收益是本机不持有后端私钥、不解密业务内容、端到端 TLS 保持；代价是看不到 HTTP 路径、Host、User-Agent、证书链与明文，也无法在本机计算 JA3/JA4。验证重点是 stream access log 中的 `$ssl_preread_server_name` 与 `$upstream_addr`：允许的 SNI 才落 C2 上游组，其余都落诱饵上游；进一步的证书链/SNI 一致性、JA3/JA4 与短连接扫描需要客户端、上游测试服务或旁路 Zeek/抓包配合观察。

全部示例只使用本机回环地址 `127.0.0.1`、`.test` 保留域名、自建测试服务、测试证书与占位符，不写真实域名、公网 IP、密钥、令牌或外部服务地址。`<ALLOWED_SNI>`、`<DECOY_SNI>` 与 `<C2_UPSTREAM>`、`<DECOY_UPSTREAM>` 对应的 TLS 服务与证书均由靶场自建；后端测试证书的 SAN 应分别覆盖对应 SNI（允许 SNI 的证书放在 C2 后端，诱饵 SNI 的证书放在诱饵后端），否则客户端会在透传握手中报证书名不匹配。本卡不提供绕过公共 CDN、隐藏第三方域名或任何面向非授权目标的部署方式；`<C2_UPSTREAM>` 与 `<DECOY_UPSTREAM>` 不得指向真实主机。

配置注入、占位符口径、日志字段与退出码对照按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。七层终止 TLS 的过滤/回源写法见同目录 [重定向器过滤与转发（nginx/iptables）](../redirector/nginx与iptables规则.md)；客户端侧 SNI 与 HTTP Host 分离对照见 [Host 与 SNI 分离的域前置客户端](../transport/域前置Host与SNI分离.md)；检测字段见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.3、2.5、3.4 节与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。本卡为静态撰写与官方文档核对，**未启动 nginx、未生成或加载证书、未在隔离靶场实际转发流量**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`ssl_preread` 只读 ClientHello，不终结 TLS**。`stream` 的 `server` 块开启 `ssl_preread on` 后，nginx 从客户端首个 TLS ClientHello 的 `server_name` 扩展取 `$ssl_preread_server_name`，从支持的版本取 `$ssl_preread_protocol`，从 ALPN 扩展取 `$ssl_preread_alpn_protocols`；随后直接 `proxy_pass $backend` 建立到上游的 TCP 连接并转发字节，不进行 TLS 握手或加密。`ngx_stream_ssl_preread_module` 不是所有自带 `--with-stream` 的构建都默认包含，需在目标主机用 `nginx -V 2>&1 | tr ' ' '\n' | grep -E 'stream|preread'` 核对 `--with-stream` 与 `--with-stream_ssl_preread_module`；未编入时 `ssl_preread` 指令在 `nginx -t` 阶段报 `unknown directive`。客户端未发 SNI（如用 IP 直连）、非 TLS 流量、ClientHello 不完整或 `preread_timeout` 内未收到数据时，`$ssl_preread_server_name` 为空并落 `default` 上游；空串在日志中通常显示为 `"-"`。
2. **`map` 的键值选择与上游组命名**。`map $ssl_preread_server_name $backend` 的普通字符串键不区分大小写，精确键优先于 `default`；本卡只用三个条目：`<ALLOWED_SNI>` 到 `c2_upstream`、`<DECOY_SNI>` 到 `decoy_upstream`、`default` 到 `decoy_upstream`。**只有允许的 SNI 才会进入 C2 上游组**，未知 SNI 与缺失 SNI 全部落诱饵，不再用正则或通配把其他名字送上 C2。不要把带端口的 `<C2_UPSTREAM>` 直接写进 map 值；若右侧写成 `host:port`，`$backend` 会变成运行期含主机名的变量，必须同时依赖 `resolver`，且会失去 `upstream` 组的失败统计与组名查表结构。官方模块文档的 SNI 分流示例同样采用“map 映射到 upstream 组名，再由 `proxy_pass $variable` 选择组”的写法，本卡沿用该结构。
3. **`resolver` 的触发条件与放置位置**。`resolver <DNS_SERVER> valid=30s ipv6=off;` 与 `resolver_timeout 2s;` 放在 `stream` 上下文，供“变量或代理目标包含主机名”时做运行期解析。本卡默认把 map 值写成 `upstream` 组名且组内 `server <C2_UPSTREAM>`、`server <DECOY_UPSTREAM>` 在靶场使用 `IP:端口` 字面量，此时 `resolver` 不会主动发起查询，保留它用于后续迁移或第 7 段注释中的 `host:port` 对照写法。若把 `<C2_UPSTREAM>` 或 map 值改成主机名而不配置可用 `resolver`，nginx 在首个命中会话会报 `no resolver defined to resolve ...`，会话失败并记录非 200 状态；不要用公网公共 DNS 作为隔离靶场依赖，`<DNS_SERVER>` 应指向靶场本地 DNS 或模拟服务。
4. **上游组、失败行为与不跨组回退**。`upstream c2_upstream` 与 `upstream decoy_upstream` 各自定义 `server` 与 `max_fails`/`fail_timeout` 等被动失败参数；`stream` 里没有 HTTP 式的上游连接池复用，每条客户端会话由 nginx 独立建立到上游的 TCP 连接，会话结束即释放。`server <C2_UPSTREAM>` 在启动时解析一次，不能在该指令里使用变量；只有一个节点时没有“下一台”，`proxy_next_upstream` 或重试都不发生。C2 后端不可达或超时时，命中 `<ALLOWED_SNI>` 的会话以 `status=502` 或 `504` 结束并在 `error_log` 写明 `connect() failed` 或 `upstream timed out`，**不会回退到诱饵组，也不会把诱饵 SNI 送到 C2**。`proxy_connect_timeout 3s` 限制到上游的 TCP 建连，`proxy_timeout 10m` 限制一条已建立会话的最长存活时间，用于覆盖长轮询和周期信标；超时后 nginx 关闭两端 TCP，客户端需要重连，这不是 HTTP 超时响应。
5. **`server` 核心五条与监听冲突**。清单行要求的核心链是 `listen <LISTEN_PORT>;`、`ssl_preread on;`、`proxy_pass $backend;`、`proxy_connect_timeout 3s;`、`proxy_timeout 10m;`。本卡在 server 内不写任何 `ssl_*` 证书指令；`stream` 与 `http` 不能在同一地址端口同时监听，若同机已有 HTTP 443（或上一张重定向器卡的 `http` 443 终止配置），必须先停用或改用其他端口，否则启动/reload 报 `bind() to 0.0.0.0:443 failed (98: Address already in use)`。Linux 上绑定 `< 1024` 端口需要 root 或 `CAP_NET_BIND_SERVICE`，普通用户启动会得到 `bind() ... failed (13: Permission denied)`；靶场非特权复现可把 `<LISTEN_PORT>` 改为 8443 等端口并同步修改客户端 `--resolve` 与防火墙。`nginx -t` 只检查语法、模块与文件（如日志路径），不检查端口是否被占用。
6. **证书由后端出示，SNI 必须与后端证书主体一致**。因为不终止 TLS，客户端访问 `<ALLOWED_SNI>:<LISTEN_PORT>` 时，TLS 握手中的 ServerHello 与证书来自 `<C2_UPSTREAM>` 后端；客户端按 `<ALLOWED_SNI>` 校验证书 SAN，此前后端证书若不覆盖 `<ALLOWED_SNI>` 会握手失败（典型 `certificate subject name does not match` / `SSL: no alternative certificate subject name matches target host name`）。诱饵后端同理应为 `<DECOY_SNI>` 准备匹配证书，否则陌生 SNI 探测会立刻看到证书异常，降低诱饵仿真度。重定向器日志看不到证书链，因此“证书链/SNI 不一致”只能在客户端错误、上游日志、Zeek `ssl.log`/`x509.log` 或抓包中判断；本卡不在重定向器上校验后端证书。
7. **访问日志字段、时间与空值口径**。`log_format sni_redirector escape=json` 输出单行 JSONL，固定字段对齐 D02 第 4 节（`ts`、`level`、`component`、`event`、`session_id`、`task_id`、`rc`、`msg`），并声明扩展字段 `remote_addr`、`sni`、`sni_class`、`protocol`、`alpn`、`upstream`、`status`、`bytes_sent`、`session_time`。`$time_iso8601` 是秒级 ISO 8601 带时区偏移，`$session_time` 单位为秒（可带小数），入库时再归一化为 D02 的 UTC 毫秒 `Z` 与 `duration_ms`；`$ssl_preread_protocol`、`$ssl_preread_alpn_protocols`、`$ssl_preread_server_name` 缺失时在日志中显示 `"-"`，`$upstream_addr` 在未连上上游时也可能为 `"-"`。`<LOG_FILE>` 目录必须对 worker 可写，日志轮转后用 `nginx -s reopen` 重开；日志含客户端地址与 SNI，仅受控靶场保留并按需脱敏，不写证书、私钥、令牌或明文载荷。
8. **模板渲染与自检边界**。本卡配置是模板，占位符在部署前替换为靶场值；**不要把 `envsubst` 直接作用在整份 nginx.conf 上**，它会把 `$ssl_preread_server_name`、`$backend`、`$upstream_addr`、`$status` 等 nginx 变量一并替换为空，导致配置语义破坏甚至 `nginx -t` 失败。只对 `<...>` 占位符用 `sed` 精确替换，并在 `nginx -t` 前用 `grep` 确认没有残留 `<...>`；临时自检应使用 `nginx -t -c /tmp/nginx.conf -p /tmp/nginx-test/`，不要覆盖系统正在运行的 nginx 配置，也不要在共享主机上直接 reload。`nginx -t` 通过只代表语法与静态文件检查通过，真正端到端行为要用 `curl --resolve` 指向回环或隔离网段分别验证允许 SNI、诱饵 SNI、未知 SNI 与空 SNI，并在测试后清理日志、渲染文件与测试证书。

### 机制取舍与部署边界

- **TLS 透传与 TLS 终止的取舍**：本卡在 `stream` 层只做 SNI 预读与 TCP 转发，优点是重定向器不持有 `<C2_UPSTREAM>`/`<DECOY_UPSTREAM>` 的私钥、不解密业务内容、客户端到后端的端到端 TLS 保持不变；代价是无法在重定向器做 HTTP 路径/头/UA 过滤、`413`/`429` 七层限流、`X-Forwarded-*` 注入与证书链校验。需要七层能力时改用 `http` 终止配置（见同目录 [重定向器过滤与转发（nginx/iptables）](../redirector/nginx与iptables规则.md)），但两者不能同时占用同一个 443 监听。
- **SNI 分流与 Host 回源的区别**：本卡只依据 ClientHello 的 SNI 选上游，不解析 TLS 内部 HTTP 请求；一旦 SNI 命中 `<ALLOWED_SNI>`，整个 TLS 会话都透传到 C2 后端，至于会话内 HTTP `Host` 是否与 SNI 一致，由后端或旁路观测。用 `<DECOY_SNI>` 或未知 SNI 访问时，客户端看到的是诱饵后端出示的证书与页面，这与“按 Host 回源”的域前置是不同的分层机制，检测时不要把两者字段混淆。
- **`map` 到上游组 vs `map` 到 `host:port`**：上游组写法让 `proxy_pass $backend` 只解析组名，地址在启动时固定、状态统计按组归属、配置审查可一眼看出允许 SNI 只指向 `c2_upstream`；直接写 `host:port` 会触发运行期 DNS 解析，必须有第 2 段 `resolver`，且会把每个 SNI 的落点分散在 map 文本里，误配风险更高。若必须指向动态地址，优先在受控的 upstream 层变更并重新 `nginx -t`。
- **单节点失败隔离**：`c2_upstream` 与 `decoy_upstream` 互不回退。C2 后端宕机时，允许 SNI 的会话直接 `502/504`，不会被转到诱饵，也不会因为诱饵正常而掩盖故障；同理诱饵后端故障不会把未知 SNI 流量送到 C2。这个“不跨组回退”是安全边界的一部分，排查时若看到跨组落点，应优先检查 `map` 是否被修改。
- **长会话与资源估算**：`proxy_timeout 10m` 允许长轮询/隧道类会话长时间占用；每条会话在 nginx 侧占客户端与上游两个连接，并按双向流量缓冲。按 `worker_connections 1024` 与 `worker_processes auto` 估算容量时，要预留扫描器突发、半开连接与 `error_log`/`access_log` 重载句柄，避免连接耗尽导致正常会话 `503`。
- **日志观测的优势与盲区**：stream access log 的 `sni`、`sni_class`、`protocol`、`alpn`、`upstream`、`status`、`bytes_sent`、`session_time` 适合做分流命中核对、短连接扫描与上游失败识别；盲区是没有 HTTP 方法/路径/Host/UA、没有证书链与 SAN、没有解密载荷与 JA3/JA4。需要这些字段时，把抓包点放在客户端到重定向器之间或上游测试服务侧，再按时间与五元组和 stream 日志关联，而不是强行在 nginx 里加解密。
- **隔离靶场边界**：所有占位域名使用 `.test` 保留域、地址使用回环或隔离网段、证书由靶场自建，后端测试服务也只监听该隔离环境；不要把本卡配置改写成面向真实公网域名或第三方主机的分流器，也不要把 `sni` 日志中的客户端地址外传。测试结束后按「清理与回滚」删除渲染配置、日志、临时证书与环境变量。

## 配置、占位符与日志

下表只列本卡用到的占位符：`<DNS_SERVER>`、`<LOG_FILE>` 沿用 D02 第 2.6/2.4 节固定占位符；`<LISTEN_PORT>`、`<ALLOWED_SNI>`、`<C2_UPSTREAM>`、`<DECOY_SNI>`、`<DECOY_UPSTREAM>` 为清单行指定的本卡扩展占位符，按 D02 第 2 节的尖括号与四层命名口径使用，尚未登记 D02 第 2 节（写卡时回填登记）。所有默认值仅用于回环或隔离靶场，不能作为对外部署值；nginx 运行时不读取 JSON 或环境变量，下表的 JSON 字段与环境变量用于记录模板参数和在渲染前取值，渲染后配置中不保留 `<...>` 占位符。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 来源 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<LISTEN_PORT>` | uint16，`443`；1–65535 | `listen_port` | `CSKF_LISTEN_PORT` | 本卡新增 | stream `server` 的 `listen` 端口；443 需 root 或 `CAP_NET_BIND_SERVICE`，非特权靶场改用 ≥1024 端口；不得与同机 `http` 监听同端口 |
| `<ALLOWED_SNI>` | host，`c2.lab.test`；1–253 字符小写 FQDN `[a-z0-9.-]` | `allowed_sni` | `CSKF_ALLOWED_SNI` | 本卡新增 | `map` 中唯一映射到 `c2_upstream` 的 SNI；必须是 `.test` 等靶场保留名；后端证书 SAN 需覆盖此名 |
| `<C2_UPSTREAM>` | host:port，`127.0.0.1:8443`；回环或隔离网段 `host:port` | `c2_upstream` | `CSKF_C2_UPSTREAM` | 本卡新增 | `upstream c2_upstream` 的 `server` 地址（自建测试 TLS C2 服务）；不得指向真实主机；写主机名时须配合 `resolver` |
| `<DECOY_SNI>` | host，`decoy.lab.test`；格式同 `<ALLOWED_SNI>` | `decoy_sni` | `CSKF_DECOY_SNI` | 本卡新增 | `map` 中显式映射到 `decoy_upstream` 的诱饵 SNI；与 `<ALLOWED_SNI>` 不同 |
| `<DECOY_UPSTREAM>` | host:port，`127.0.0.1:9443`；格式同 `<C2_UPSTREAM>` | `decoy_upstream` | `CSKF_DECOY_UPSTREAM` | 本卡新增 | `upstream decoy_upstream` 的 `server` 地址（自建诱饵测试 TLS 站点）；不得指回本监听形成环路 |
| `<DNS_SERVER>` | ip[:port]，`127.0.0.1:53`；默认端口 53 | `dns_server` | `CSKF_DNS_SERVER` | D02 第 2.6 节 | `stream` 内 `resolver` 的地址；仅当变量或上游含主机名时需要，靶场用本地 DNS 或模拟服务 |
| `<LOG_FILE>` | path，`./cskf.jsonl`（D02 默认；本卡 JSON 示例用 `/tmp/nginx-test/logs/sni_redirector.jsonl`），≤260 字符 | `log_file` | `CSKF_LOG_FILE` | D02 第 2.4 节 | `stream` 的 `access_log` JSONL 输出文件；worker 需可写其目录，仅受控靶场保留，测试后删除 |

本卡的模板参数记录示例（合法 JSON，仅作渲染前取值与交接记录，nginx 不直接读取；字段名与上表一致，用 `jq -e . sni-redirector.json >/dev/null` 校验）：

```json
{
  "listen_port": 443,
  "allowed_sni": "c2.lab.test",
  "c2_upstream": "127.0.0.1:8443",
  "decoy_sni": "decoy.lab.test",
  "decoy_upstream": "127.0.0.1:9443",
  "dns_server": "127.0.0.1:53",
  "log_file": "/tmp/nginx-test/logs/sni_redirector.jsonl"
}
```
条件：仅在隔离靶场临时目录使用；域名均为 `.test` 保留名、地址均为回环，不含真实域名、地址、令牌、凭据与私钥；不投递到公共 nginx 配置目录，测试后删除。
检测/噪声：该 JSON 仅用于渲染前记录，nginx 不从它读取配置，不产生网络行为；模板渲染后若残留 `<...>`，`nginx -t` 会失败，属于参数未替换而非网络事件。

`stream` 的访问日志按 D02 第 4 节字段名写成 JSON Lines（UTF-8 无 BOM，每行一个完整 JSON 对象，单条 ≤4 KiB，不写 `null` 占位）：固定字段 `ts`（此处原样为 nginx `$time_iso8601`，入库归一化为 UTC 毫秒 `Z`）、`level`（固定 `INFO`）、`component`（固定 `sni-redirector`）、`event`（固定 `stream.session`）、`session_id`（空串）、`task_id`（空串）、`rc`（由 `map $status $stream_rc` 归为 0–4）、`msg`（固定短句）；可选/扩展字段 `remote_addr`（`$remote_addr:$remote_port`）、`sni`（`$ssl_preread_server_name`）、`sni_class`（`allowed`/`decoy`/`unknown`/`empty`）、`protocol`（`$ssl_preread_protocol`）、`alpn`（`$ssl_preread_alpn_protocols`）、`upstream`（`$upstream_addr`）、`status`（stream 会话状态，不是 HTTP 状态）、`bytes_sent`（`$bytes_sent`）、`session_time`（`$session_time`，单位秒；入库时换算为 `duration_ms`）。变量无值时 nginx 输出 `"-"`，读取 JSONL 时按字符串处理。

虚构的访问日志示例（时间戳、端口、字节数与耗时为示意值，不是实测输出）：一行允许 SNI 命中 C2 上游、一行诱饵 SNI 命中诱饵上游、一行未知 SNI 落诱饵、一行空 SNI/非 TLS 超时、一行允许 SNI 但上游连接失败：

```jsonl
{"ts":"2026-12-23T08:00:00+00:00","level":"INFO","component":"sni-redirector","event":"stream.session","session_id":"","task_id":"","rc":0,"msg":"stream session closed","remote_addr":"127.0.0.1:54321","sni":"c2.lab.test","sni_class":"allowed","protocol":"TLSv1.3","alpn":"h2","upstream":"127.0.0.1:8443","status":200,"bytes_sent":512,"session_time":0.842}
{"ts":"2026-12-23T08:00:03+00:00","level":"INFO","component":"sni-redirector","event":"stream.session","session_id":"","task_id":"","rc":0,"msg":"stream session closed","remote_addr":"127.0.0.1:54322","sni":"decoy.lab.test","sni_class":"decoy","protocol":"TLSv1.3","alpn":"http/1.1","upstream":"127.0.0.1:9443","status":200,"bytes_sent":1284,"session_time":0.215}
{"ts":"2026-12-23T08:00:05+00:00","level":"INFO","component":"sni-redirector","event":"stream.session","session_id":"","task_id":"","rc":0,"msg":"stream session closed","remote_addr":"127.0.0.1:54323","sni":"scan.lab.test","sni_class":"unknown","protocol":"TLSv1.2","alpn":"-","upstream":"127.0.0.1:9443","status":200,"bytes_sent":64,"session_time":0.031}
{"ts":"2026-12-23T08:00:10+00:00","level":"INFO","component":"sni-redirector","event":"stream.session","session_id":"","task_id":"","rc":1,"msg":"stream session closed","remote_addr":"127.0.0.1:54324","sni":"-","sni_class":"empty","protocol":"-","alpn":"-","upstream":"127.0.0.1:9443","status":400,"bytes_sent":0,"session_time":5.001}
{"ts":"2026-12-23T08:00:12+00:00","level":"INFO","component":"sni-redirector","event":"stream.session","session_id":"","task_id":"","rc":2,"msg":"stream session closed","remote_addr":"127.0.0.1:54325","sni":"c2.lab.test","sni_class":"allowed","protocol":"TLSv1.3","alpn":"h2","upstream":"127.0.0.1:8443","status":502,"bytes_sent":0,"session_time":0.005}
```
条件：仅在已授权隔离靶场运行；`<LOG_FILE>` 由调用方以受控权限创建与轮转，测试后脱敏或删除，不提交入库；每行可用 `jq -c .` 校验，字段值只来自靶场占位域名与回环地址。
检测/噪声：日志为 nginx 自产观测，不是进程内遥测；`sni`、`sni_class`、`upstream` 共同体现“允许 SNI 才转发 C2、未知 SNI 落诱饵”，`status` 与 `session_time` 体现上游失败和短连接；正常扫描器、健康检查与主动探测也会产生 `unknown`/`empty` 与短会话，需结合资产与频率判断。

### 日志字段来源与检测用途

下表把 `log_format sni_redirector` 中每个字段与 nginx 变量、D02 口径及检测用途对应起来；`log_format` 中固定字段每行必出，变量无值时输出空值或 `"-"`（不要按 JSON `null` 解析）。

| 字段 | nginx 来源 | D02 口径与说明 | 检测用途 |
| --- | --- | --- | --- |
| `ts` | `$time_iso8601` | 秒级 ISO 8601 带时区偏移；入库归一化为 UTC 毫秒 `Z` | 与 `error_log`、旁路抓包/Zeek 按时间对齐 |
| `level` | 常量 `"INFO"` | 枚举合法；失败详情不在此字段，而在 `status` 与 `error_log` | 日志级别过滤与采集管线统一 schema |
| `component` | 常量 `"sni-redirector"` | 小写短名，本卡固定 | 多组件日志中区分来源 |
| `event` | 常量 `"stream.session"` | 小写点分事件名 | 统一事件聚合，便于按会话检索 |
| `session_id`、`task_id` | 空串 | 本卡不解析 D03/D04 信封，无会话/任务上下文 | 与业务层日志关联时留空，不伪造 ID |
| `rc` | `$stream_rc`（由 `$status` map） | 0–4 分类值，与第 4 段 map 对应 | 快速统计成功/参数/网络/权限类会话比例 |
| `msg` | 常量 `"stream session closed"` | 单行短句 ≤256 字符 | 人类可读摘要，不承载动态敏感内容 |
| `remote_addr` | `$remote_addr:$remote_port` | 对端 `IP:端口`，不含 URL userinfo | 扫描源聚合、同一源多 SNI 探测识别；仅靶场保留，外传前脱敏 |
| `sni` | `$ssl_preread_server_name` | 缺失时为 `"-"`；本卡声明的扩展字段 | 核对允许/诱饵/未知 SNI；枚举扫描时出现大量不同值 |
| `sni_class` | `$sni_class`（map） | `allowed`/`decoy`/`unknown`/`empty` | 直接区分定向探测与无 SNI 扫描；与 `upstream` 交叉验证分流是否被改表 |
| `protocol` | `$ssl_preread_protocol` | 预读 ClientHello 支持的最高 TLS 版本；非 TLS/未读到为 `"-"` | 区分 TLS 探测与明文探活；与旁路 JA3/JA4 关联的轻量线索 |
| `alpn` | `$ssl_preread_alpn_protocols` | 预读 ALPN 列表；无该扩展时为 `"-"` | 识别客户端类型/库指纹的辅助字段（如 `h2`、`http/1.1`） |
| `upstream` | `$upstream_addr` | 实际连接的上游地址；未连接时为 `"-"` 或多地址列表 | 判据核心：`allowed` 应落 `<C2_UPSTREAM>`，其余应落 `<DECOY_UPSTREAM>` |
| `status` | `$status` | stream 会话状态（200/400/502/503/504 等），不是 HTTP 状态 | 结合 `error_log` 区分正常结束、预读超时、上游失败与资源不足 |
| `bytes_sent` | `$bytes_sent` | 发送到客户端的字节数（不是缓冲区大小） | 短连接扫描常配 `session_time` 极小、字节数很低；长会话/下载型流量数值更高 |
| `session_time` | `$session_time` | 会话持续时间，单位秒（可带小数）；入库换算 `duration_ms` | 区分周期信标、长连接与亚秒级探测；按源与 SNI 计算分布 |

| 退出码 / rc | 短码 | 触发场景（本卡配置校验与运行） |
| --- | --- | --- |
| 0 | `E_OK` | `nginx -t` 返回 0（输出 `syntax is ok`、`test is successful`）；`nginx -s reload` 成功；会话正常完成且访问日志记录 `status=200`、`rc=0` |
| 1 | `E_ARG` | `nginx -t` 失败：指令拼写错误、缺分号/花括号、`listen` 端口非法、占位符未替换、未知指令或模块未编入（如无 `ssl_preread`）；进程退出码与 nginx `-t` 一致为 1 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 运行期上游拒绝连接或不可达（会话 `status=502`、`rc=2`）、连接或会话超时（`status=504`、`rc=2`）、无可用上游或资源不足（`status=503`、`rc=2`）；nginx 主进程不因此退出，退出码/rc 用于日志与检测归类 |
| 3 | `E_VERIFY` | TLS 证书链或 SAN 与 SNI 不一致、JA3/JA4 异常由客户端、上游或旁路观测确认；透传层不在 nginx 终止 TLS，故不产生独立 nginx 退出码，访问日志只记录会话状态 |
| 4 | `E_PERM` | 非 root 或缺少 `CAP_NET_BIND_SERVICE` 绑定 `<LISTEN_PORT>=443` 失败（`bind() ... failed (13: Permission denied)`）；worker 账户无权写 `<LOG_FILE>` 或其目录；配置/证书路径对运行账户不可读 |

说明：nginx 自身的配置测试与启动命令只使用退出码 0/1；表中 2–4 的短码与 `rc` 是 D02 第 5 节在访问日志和事件归类中的对照值，不表示 nginx 进程以 2–4 退出。`nginx -s reload` 只向主进程发送信号，客户端命令可能返回 0 而实际重载失败，需以 `error_log` 中是否出现新错误为准。

构建：`nginx` 配置无需编译；将下方第 1–7 段按序拼合为模板 `sni-stream.conf.in`（UTF-8 无 BOM，删除各段首行 `# ===== ... =====` 标注），再用 `sed -e 's|<LISTEN_PORT>|443|g' -e 's|<ALLOWED_SNI>|c2.lab.test|g' -e 's|<C2_UPSTREAM>|127.0.0.1:8443|g' -e 's|<DECOY_SNI>|decoy.lab.test|g' -e 's|<DECOY_UPSTREAM>|127.0.0.1:9443|g' -e 's|<DNS_SERVER>|127.0.0.1:53|g' -e 's|<LOG_FILE>|/tmp/nginx-test/logs/sni_redirector.jsonl|g' sni-stream.conf.in > /tmp/nginx.conf` 渲染，并用 `grep -nE '<[A-Z0-9_]+>' /tmp/nginx.conf && echo 'unreplaced placeholder' && exit 1 || true` 确认无残留占位符；不要对整份配置使用 `envsubst`。

校验：`nginx -V 2>&1 | tr ' ' '\n' | grep -E 'stream|preread'`（确认 `--with-stream` 与 `--with-stream_ssl_preread_module`，nginx 1.24+/基线 1.26+）；`mkdir -p /tmp/nginx-test/logs && nginx -t -c /tmp/nginx.conf -p /tmp/nginx-test/`（返回 0 且输出 `syntax is ok` / `test is successful`，返回 1 表示配置测试失败）；`jq -e . sni-redirector.json >/dev/null` 与 `jq -c . <LOG_FILE> >/dev/null`（按本机 jq 1.7+ 语法校验 JSON 与 JSONL）；另用 `curl -sS --cacert ./certs/ca.crt --resolve c2.lab.test:443:127.0.0.1 https://c2.lab.test/ -o /dev/null -w '%{http_code}\n'` 之类靶场命令分别验证允许/诱饵/未知 SNI（仅隔离靶场）。

### 隔离靶场拓扑与手工复验步骤

拓扑固定为三类角色，全部在同一隔离主机或隔离网段内：客户端（`127.0.0.1` 随机源端口）→ 本卡 nginx stream 监听 `<LISTEN_PORT>`（默认 `443`，非 root 可用 `8443`）→ 命中 `<ALLOWED_SNI>` 时到 `<C2_UPSTREAM>`（默认 `127.0.0.1:8443` 上的自建测试 TLS 服务），其余到 `<DECOY_UPSTREAM>`（默认 `127.0.0.1:9443` 上的自建诱饵 TLS 站点）。nginx 不加载任何证书；测试证书分别放在两个后端服务上，C2 测试证书 SAN 覆盖 `<ALLOWED_SNI>`，诱饵测试证书 SAN 覆盖 `<DECOY_SNI>`。

1. **准备后端测试服务**：在隔离目录用 OpenSSL 3.x 分别生成 `<ALLOWED_SNI>`、`<DECOY_SNI>` 的自签测试证书与私钥（仅测试、不提交），把对应证书加载到两个自建 TLS 测试服务并分别监听 `<C2_UPSTREAM>` 与 `<DECOY_UPSTREAM>`；为便于识别，可让两个后端返回不同但非敏感的测试页，记录其启动日志。
   - 预期：`ss -lntp` 可见两个本地 TLS 测试端口在监听；nginx 侧不出现任何证书文件路径。
   - 失败时：检查是否把测试服务绑到了非回环地址或与 nginx 监听端口冲突。
2. **渲染配置并静态校验**：按上方 `构建：` 命令只替换 `<...>` 占位符得到临时 `/tmp/nginx.conf`，用 `grep -nE '<[A-Z0-9_]+>'` 确认无残留占位符；执行 `nginx -V 2>&1 | tr ' ' '\n' | grep -E 'stream|preread'` 核对模块，再执行 `nginx -t -c /tmp/nginx.conf -p /tmp/nginx-test/` 应返回 0。
   - 预期：输出 `syntax is ok` 与 `test is successful`，退出码 0。
   - 失败时：`unknown directive "ssl_preread"` 表示模块未编入/未加载；语法错误按行号修正后重新渲染，不要带错启动。
3. **启动临时实例并确认监听**：用独立前缀与临时 PID 启动测试实例（不要覆盖系统实例），例如以 root 或带绑定权限的账户运行 `nginx -c /tmp/nginx.conf -p /tmp/nginx-test/`；执行 `ss -lntp | grep :<LISTEN_PORT>` 确认监听来自本次测试 nginx，并确认 `error_log` 无 `bind()` 报错。
   - 预期：监听地址为 `0.0.0.0:<LISTEN_PORT>` 或 `*:<LISTEN_PORT>`，进程为本次测试 worker。
   - 失败时：`Permission denied` 改端口或以具备绑定权限的账户运行；`Address already in use` 先停冲突服务。
4. **验证允许 SNI 命中 C2**：执行 `curl -sS --cacert ./certs/ca.crt --resolve <ALLOWED_SNI>:<LISTEN_PORT>:127.0.0.1 https://<ALLOWED_SNI>/ -o /dev/null -w '%{http_code}\n'`（端口 443 时省略 `:<LISTEN_PORT>` 语法差异按 `curl` 8.x `--resolve` 规则写）；预期由测试 C2 后端返回响应，随后 `jq -c 'select(.sni=="<ALLOWED_SNI>")' <LOG_FILE>` 应看到 `sni_class=allowed`、`upstream=<C2_UPSTREAM>`、`status=200`、`rc=0`。
   - 预期：客户端收到 C2 测试页；日志 `sni`、`sni_class`、`upstream`、`status`、`rc` 同时符合预期。
   - 失败时：若客户端报证书名不匹配，检查 C2 后端证书 SAN 是否覆盖 `<ALLOWED_SNI>`；若日志落 `decoy_upstream`，检查 `<ALLOWED_SNI>` 拼写与渲染结果。
5. **验证诱饵 SNI 与未知 SNI**：用 `--resolve <DECOY_SNI>:<LISTEN_PORT>:127.0.0.1` 访问 `<DECOY_SNI>`，日志应为 `sni_class=decoy`、`upstream=<DECOY_UPSTREAM>`；再用未配置的 `scan.lab.test` 或随意名称访问，日志应为 `sni_class=unknown`、`upstream=<DECOY_UPSTREAM>`，同时确认 C2 测试服务没有收到该连接。若使用自签诱饵证书，客户端校验失败属预期证书名/信任问题，不等同于 nginx 分流错误。
   - 预期：两个 SNI 的 `upstream` 都是 `<DECOY_UPSTREAM>`；诱饵后端日志出现对应来源连接，C2 后端无新增连接。
   - 失败时：未知名称若落 C2，检查 `map` 是否被加入宽匹配或 `default` 被改到 `c2_upstream`，立即回滚。
6. **验证空 SNI 与非 TLS**：用 `openssl s_client -connect 127.0.0.1:<LISTEN_PORT> -noservername` 或直接 `nc 127.0.0.1 <LISTEN_PORT>` 建立连接后不发送 ClientHello，等待约 5 秒，日志应出现 `sni_class=empty`、`status=400`、`rc=1`、`session_time` 约 5 秒的记录；发送明文 `GET / HTTP/1.0` 也会因读不到合法 ClientHello 走向诱饵或预读失败，按日志字段判读即可。
   - 预期：无 SNI 的会话不进入 C2；慢连接在 `preread_timeout` 后断开并写日志。
   - 失败时：若长时间无日志，核对 `access_log` 路径与 `preread_timeout` 是否被改大；若落 C2，检查 `default` 映射。
7. **验证上游失败与日志关联**：临时停掉 `<C2_UPSTREAM>` 测试服务后再用 `<ALLOWED_SNI>` 访问，预期客户端 TCP/TLS 失败，`<LOG_FILE>` 出现 `sni_class=allowed`、`status=502`、`rc=2`，`error_log` 出现 `connect() failed`；同时确认诱饵 SNI 访问仍可正常到诱饵，且没有出现跨组转发。
   - 预期：失败只影响允许 SNI 会话；诱饵组独立正常。
   - 失败时：若出现 allowed→decoy 或 unknown→c2 的落点，按分流规则被改表处理，不把它当作高可用设计。
8. **停止与清场**：测试完成后用临时前缀/PID 停止测试 nginx，确认端口释放；删除 `/tmp` 临时配置、临时前缀、测试证书/私钥、参数 JSON 与测试日志；按「清理与回滚」恢复环境变量与系统设置，并核对仓库仅保留本卡 Markdown。

### 常见误配与排查对照

| 现象 | 最可能原因 | 核查命令或字段 | 修复方向 |
| --- | --- | --- | --- |
| `nginx -t` 报 `unknown directive "ssl_preread"` | 未编入/未加载 `ngx_stream_ssl_preread_module` | `nginx -V 2>&1` | 换用含该模块的官方包或重新构建，核对动态模块路径后再 `nginx -t` |
| `nginx -t` 报参数/语法错误 | 占位符未替换、`sed` 漏项、花括号不匹配 | `grep -nE '<[A-Z0-9_]+>'`、`nginx -t` 行号 | 重新渲染所有占位符，逐段拼合后检查 `stream`/`server` 括号闭合 |
| `bind() ... failed (13: Permission denied)` | 非 root 且无 `CAP_NET_BIND_SERVICE` 绑定 443 | `id`、`error_log` | 以具备权限的账户启动，或把 `<LISTEN_PORT>` 改 ≥1024 |
| `bind() ... failed (98: Address already in use)` | 同端口被旧 nginx/http 服务占用 | `ss -lntp` | 停冲突服务或改端口，避免 `stream` 与 `http` 同端口 |
| 会话日志出现 `no resolver defined` | map 右侧或上游变量含主机名但 `resolver` 缺失/不可用 | `nginx -T`、`error_log` | 恢复 upstream 组名 + IP 字面量，或修正 `<DNS_SERVER>` 解析 |
| 允许 SNI 落 `decoy_upstream` | `<ALLOWED_SNI>` 渲染值拼写错误、大小写/尾点不符、客户端 ECH | 日志 `sni`、`sni_class`、`upstream` | 核对 map 渲染值；靶场客户端关闭 ECH，检查 SNI 实际发送值 |
| 未知 SNI 落 `c2_upstream` | `default` 被改、加入通配或正则误匹配 | 日志 `sni_class`、`upstream`，`nginx -T` | 恢复“仅 `<ALLOWED_SNI>` 精确映射 c2_upstream”，回滚并复验 |
| 客户端证书名不匹配 | 后端证书 SAN 不覆盖客户端访问的 SNI | `openssl s_client -servername ... -showcerts` | 为 C2/诱饵后端分别配置覆盖对应 SNI 的测试证书 |
| 日志文件为空或缺失 | `<LOG_FILE>` 目录不可写、权限/SELinux 拦截、buffer 未 flush | `error_log`、目录权限 | 修正目录权限/标签，等待 `flush=5s` 或停止实例后查看文件 |
| 日志中出现大量 `status=400` | 扫描/探活连上不发 ClientHello；上层探测明文端口 | 日志 `sni_class=empty`、`session_time≈5` | 属预期检测信号；确认不是正常业务客户端未完成握手 |
| 大量 `status=502/504` 且集中 allowed | C2 测试服务未启动、地址端口错或路由拦截 | `error_log` 的 `connect() failed`/`upstream timed out` | 检查 `<C2_UPSTREAM>` 监听与地址，恢复后端后再复验 |
| `envsubst` 后配置坏掉 | 整份配置被替换了 `$ssl_preread_server_name` 等变量 | `grep -n '\$'` 与渲染前对比 | 弃用 `envsubst`，只用 `sed` 精确替换 `<...>` 占位符 |

## 代码单元

模板按职责分为 7 段，下方每段依次给出解析、代码块与 `条件：`、`检测/噪声：` 两行。各段按源码顺序排列，拼合后（去掉每块首行 `# ===== nginx.conf 第 n/7 段 ... =====` 段标注注释）即得完整可校验的 `nginx.conf` 模板：`stream {` 在第 1 段开启，`server {` 在第 6 段开启并在第 7 段闭合，`stream` 在第 7 段末尾闭合。nginx 配置本身支持 `#` 注释，块内注释随配置一同复制即可；JSON 与 JSONL 不允许注释，解释只写在正文。

### 1. 文件头、运行前提、main/events 与 stream 入口

本段给出 `nginx.conf` 的用途、模块与权限前提、主进程参数（`user`、`worker_processes`、`worker_rlimit_nofile`、`worker_shutdown_timeout`、`pid`、`error_log`）以及 `events` 连接调度参数，并在末尾开启 `stream` 上下文与 `preread_timeout`。这些全局项决定 worker 账户、连接上限、文件描述符与预读等待上限，不参与 SNI 分流；模块未编译或配置语法错误会在 `nginx -t` 阶段被拒绝。

```nginx
# ===== nginx.conf 第 1/7 段：文件头、运行前提与 main/events 上下文 =====
# nginx stream ssl_preread SNI 分流与 TLS 透传配置（R-C2X-97）
# 用途：在 stream 四层按 ClientHello 中的 SNI 把连接分流到 C2 上游或诱饵上游；
#       全程不终止 TLS，只预读 SNI；未命中或缺失 SNI 的连接一律透传到诱饵上游。
# 输入：模板占位符 <LISTEN_PORT>、<ALLOWED_SNI>、<C2_UPSTREAM>、<DECOY_SNI>、
#       <DECOY_UPSTREAM>、<DNS_SERVER>、<LOG_FILE>；渲染后先执行 nginx -t 再 reload。
# 依赖：nginx 1.24+（基线 1.26+），需编入 ngx_stream_module、
#       ngx_stream_ssl_preread_module、ngx_stream_map_module、
#       ngx_stream_upstream_module、ngx_stream_log_module、ngx_stream_proxy_module；
#       用 nginx -V 2>&1 | tr ' ' '\n' | grep -E 'stream|preread' 核对。
# 权限：绑定 <LISTEN_PORT>（默认 443）需 root 或 CAP_NET_BIND_SERVICE；
#       worker 账户需能写 <LOG_FILE> 所在目录，error_log 路径同理。
# 边界：仅用于自有域名、自建测试服务与已授权隔离靶场；不含真实域名、地址、密钥与证书。
# 最小验证顺序：渲染占位符 -> nginx -t -c /tmp/nginx.conf -p /tmp/nginx-test/ -> 启动临时实例
#             -> 用 curl 或 openssl s_client 按不同 SNI 对照上游 -> 查看 JSONL 访问日志。
# 模块核对：若发行版把 stream 模块拆成动态包，需要按发行版文档 load_module 加载
#           ngx_stream_module.so / ngx_stream_ssl_preread_module.so 后再使用本配置；
#           本卡不写死发行版路径，统一以 nginx -V 输出作为是否可用的判据。
# 不要把本模板直接覆盖正在运行的系统 nginx.conf；先渲染到临时路径，用 -c 指定。
# 文件职责：本模板只构建一个 stream 入口和 SNI 分流所需的最少模块；
#             不包含任何 http 站点、location 或证书配置，便于审计“是否终止 TLS”。
# 部署方式说明：单机靶场推荐渲染到 /tmp 并用 `-c ... -p ...` 启动独立实例；
#               若作为系统 nginx 的 stream 片段，需要合并到已经存在的顶层 nginx.conf，
#               保持只能有一个 events{}，且 stream 块不能嵌套在 http 内。
# 兼容性提示：不同发行版的 nginx 默认账户、PID 与日志目录不同（如 /run/nginx.pid、
#             /var/run/nginx.pid、/var/log/nginx），渲染前按目标机实际路径调整；
#             本模板中的目录只是常见 Linux 发行版示意，不是 Windows 路径。
# 安全提示：error_log 与 access_log 可能暴露客户端地址、SNI 与探测节奏，目录权限应限制为
#           仅实验用户/采集代理可读；不要把日志直接放在仓库目录或共享目录中。
# 可在靶场以非 root 运行：改用 8443 等端口 + 临时前缀 + 自定义 pid/日志目录；
# 但 443 是 TLS 默认端口，用 8443 验证时客户端 --resolve/URL 必须显式带端口。

# 运行账户：发行版包通常为 nginx；容器或源码构建按实际低权限账户改，不用 root 拉起 worker。
user nginx;
# 按 CPU 核数派生 worker；靶场单核也可固定为 1，便于把访问日志与单个 worker 对照。
worker_processes auto;
# 每个 worker 的可打开文件描述符上限：单连接占客户端与上游两个句柄，留出日志与重载余量。
worker_rlimit_nofile 8192;
# reload/stop 时等待已有长连接结束的上限；超过后 worker 强制退出，避免 10m 会话拖住重载。
worker_shutdown_timeout 30s;
# 主进程 PID 文件：相对 -p 前缀（临时验证用 /tmp/nginx-test/logs/nginx.pid），reload/reopen 依赖它。
pid logs/nginx.pid;

# daemon 与 master_process 保持默认（on）；靶场若用 systemd 管理，不要改成 off，
# 否则 nginx -s reload / PID 文件与进程监督的行为会改变，不便于复现和清理。
# 错误日志：相对 -p 前缀写到 logs/ 下，记录绑定失败、上游连接失败、预读超时与配置报错；
# 不记录 TLS 明文与密钥；系统安装时可改为发行版实际日志目录并按清理步骤删除测试日志。
error_log logs/sni_redirector_error.log warn;
# 日志级别 warn 适合靶场：记录绑定、上游与预读错误，同时避免每个连接都写 info/debug；
# 排障时可临时在独立测试前缀中改 info，定位后恢复 warn 并按清理步骤删除测试日志。

# events 与 stream 同级：只放连接调度参数，本卡不启用 http 上下文，避免与 stream 抢 443。
events {
    # 单 worker 同时连接上限；每条透传会话同时消耗 1 个客户端连接与 1 个上游连接。
    worker_connections 1024;
    # 若同时开多条长会话，按 worker_connections × worker_processes 估算连接容量，
    # 不要只按客户端数量配置 worker_connections，否则大量重连时后端与前端句柄会同时吃紧。
    # 唤醒时尽量批量 accept，降低扫描器短连接突发时的上下文切换次数。
    multi_accept on;
}

# stream 四层上下文从这里开始；第 2–7 段保持缩进，在第 7 段末尾闭合。
# 本文件不定义 http 块：同一个 listen 443 不能在 http 与 stream 两个上下文里同时出现，
# 需要七层过滤（看 Host/URI/UA）时使用另一张卡或换用不同端口，二者不要混跑。
stream {
    # 预读 ClientHello 的等待上限；客户端连上后不发数据或发非 TLS 数据，5s 后断开并记 400。
    # preread_timeout 与 proxy_timeout 不同：前者只看客户端首个 ClientHello 前的等待，
    # 后者管上游 TCP 已建立后的整条会话存活时间；二者分别对应 400 与 504/正常关闭。
    # 若客户端在 TLS 之前先发明文 HTTP（端口探活），数据不足以解析 SNI，会按 default 处理。
    # 启动时校验：nginx 在主进程解析配置阶段检查 stream 指令与模块，失败会输出到 stderr
    # 与 error_log 并拒绝启动；worker 启动后再绑定端口，bind 权限错误只在启动日志/error_log 出现。
    # 预读模块所需内存很小：每条新连接只在预读阶段保留 ClientHello 缓冲，超时或解析完成后
    # 即进入中继；大量半开连接会同时占用预读缓冲与连接槽，必要时限制来源网段。
    # 调试方式：临时把 error_log 级别改 info 可看到更多上游与预读事件，完成后恢复 warn；
    # 不要把 debug 级别长期打开，它会写大量事件并拖慢高连接数下的处理。
    # 时钟与日志：容器或虚拟机的系统时间应同步，否则 stream 日志 ts 与旁路抓包时间会错位，
    # 影响“同一五元组/同一时间窗”关联；本模板不写时区，按主机本地时区偏移输出。
    preread_timeout 5s;
```
条件：见卡头前提；本段另需 nginx 构建含 `--with-stream`（`nginx -V` 核对），运行账户有启动权限并对 `error_log` 与 `<LOG_FILE>` 目录可写；`stream` 块在第 7 段末尾闭合，拼合校验前不要单独截取本段。
检测/噪声：初始化阶段只产生 `error_log` 启动记录与进程/文件描述符占用；不发起上游连接、不写访问日志，建立会话前没有 SNI 观测。

### 2. `resolver` 与 SNI 分流 `map`

本段在 `stream` 上下文设置运行期 DNS 解析器 `resolver <DNS_SERVER>` 与 `resolver_timeout`，随后用 `map $ssl_preread_server_name $backend` 建立分流表：`<ALLOWED_SNI>` 映射到 `c2_upstream`，`<DECOY_SNI>` 与 `default` 映射到 `decoy_upstream`。map 的普通字符串键按不区分大小写的精确比较，空 SNI 与非 TLS 落到 `default`；只有精确命中 `<ALLOWED_SNI>` 的会话才可能进入 C2 上游组。若把 map 右侧改为 `host:port` 字面量，`$backend` 会含主机名并必须依赖本段 `resolver`，否则报 `no resolver defined to resolve ...`。

```nginx
# ===== nginx.conf 第 2/7 段：resolver 与 SNI 到上游组的分流 map =====

    # 运行期 DNS 解析器：仅当代理目标变量或上游地址中含主机名时使用（例如把 map 值
    # 直接写成 host:port，或后续把 upstream server 改为运行期变量）；缺少本指令时
    # nginx 会报 no resolver defined to resolve ...。本卡默认 map 只写 upstream 组名，
    # 且组内 server 用 IP 字面量，因此保留本指令不会发起实际查询，也不影响靶场结果。
    resolver <DNS_SERVER> valid=30s ipv6=off;
    # 解析器参数说明：valid=30s 是 DNS 结果缓存时间，ipv6=off 避免隔离靶场内 IPv6 查询
    # 无响应拖慢会话；靶场 DNS 服务未启动时，仅当变量含主机名才会触发查询与失败。
    # DNS 查询超时与缓存策略分离：解析失败或超时按上游连接失败处理，不阻塞事件循环。
    resolver_timeout 2s;

    # 键来源：$ssl_preread_server_name 是 ngx_stream_ssl_preread_module 从 ClientHello
    # 的 server_name 扩展解出的主机名（RFC 6066 SNI 不含端口、路径与 scheme）；客户端未携带
    # 该扩展、发送非 TLS 数据、ClientHello 被截断或预读超时时，该变量为空串。
    # 核心分流表：以 ClientHello 的 SNI 变量 $ssl_preread_server_name 作为键。
    # map 字符串匹配默认不区分大小写，精确键优先于 default；未发 SNI 时变量为空串，
    # 同样落到 default。只有 <ALLOWED_SNI> 精确命中才进入 c2_upstream，其余全部走诱饵。
    map $ssl_preread_server_name $backend {
        # 允许的 C2 SNI：必须是完整 FQDN，不含端口、通配符或前导点；渲染后与占位符一致。
        <ALLOWED_SNI>      c2_upstream;
        # 明确的诱饵 SNI：主动探测命中此名时也指向诱饵站，返回与真实站点一致的内容。
        <DECOY_SNI>        decoy_upstream;
        # 未知 SNI、空 SNI、非 TLS 连接：统一回落到诱饵上游，不暴露 C2 后端地址。
        default            decoy_upstream;
    }

    # 匹配顺序说明：本 map 未启用 hostnames; 参数，键按普通字符串比较；不要写 *.lab.test，
    # 需要通配时单独评估后缀匹配范围，避免宽匹配把扫描者的 SNI 误送到 c2_upstream。
    # 大小写与尾点：map 默认不区分大小写，但客户端 SNI 通常为小写 FQDN；带尾点或不规范
    # 大小写的扫描值不会被归一化成允许名，会落 default，这符合“只放行精确允许名”的目标。
    # 国际化域名：SNI 中传输的是 IDNA A-label（xn-- 前缀），本卡只写 ASCII 占位名；
    # 若靶场把域名写成本地化 Unicode 文本，渲染前必须转成 A-label，否则无法匹配。
    # 性能与误配：map 是静态哈希表，不在每条会话上跑正则；因此键值拼写错误不会在
    # `nginx -t` 阶段报错（值只是字符串），而会在运行期被当作未知上游名解析失败；
    # 修改 <ALLOWED_SNI>/<DECOY_SNI> 后务必用日志的 sni_class 与 upstream 复验。
    # 若把 map 右侧改为直接填 <C2_UPSTREAM>/<DECOY_UPSTREAM>（host:port），则必须保证
    # 上方 resolver 可用，且会失去 upstream 组的被动失败统计与按组名查表的结构。
    # 若客户端使用 ECH/ESNI 加密 SNI，预读可能读不到明文 SNI 并落到 default 诱饵上游；
    # 本卡不配置 ECH 处理，检测侧应将“预期允许 SNI 却落诱饵”的组合纳入核对范围。
    # 若同一个后端需要多个允许 SNI，应在 map 中逐行列出，每行一个精确 FQDN 指向
    # c2_upstream；不要用正则硬凑，以便日志与变更审查能逐条核对允许清单。
    # 修改映射后先 nginx -t，再 nginx -s reload；验证时用不同 SNI 的客户端分别对照上游。
    # reload 后旧连接保持原上游，新建立的连接才按新 map 选择，测试时应新开会话。
    # DNS 解析器写法提醒：<DNS_SERVER> 为 ip 或 ip:port（D02 第 2.6 节），靶场自建 DNS
    # 需在隔离网段可达；不要写成带 http:// 的 URL，也不要把公网递归 DNS 当靶场依赖。
    # 如果只用 IP 字面量上游且从不改动态地址，resolver 不会参与转发，但仍建议保留并
    # 在注释中说明原因，便于后续迁移时不会漏配 resolver。
    # map 值只在配置加载/重载时确定，不会因 SNI 中混入控制字符或超长字符串改变匹配规则；
    # 超长或非法 SNI 不命中任何精确键，落 default 诱饵，日志中仍按原样转义记录（限长由采集端控制）。
    # 若需审计允许清单，推荐把 map 条目保持“一域名一行”，不要合并多个域名到一行或使用正则；
    # 这样 diff 配置、代码审查与检测规则都能直接列出允许 SNI 的完整集合。
    # 不要在 map 中引用 $backend 自身或其他 session 变量；源变量固定为 $ssl_preread_server_name，
    # 避免形成变量求值环或在预读完成前提前求值。
    # 当前 map 不匹配任何正常浏览器访问 <ALLOWED_SNI> 以外的域名，因此公开扫域名时
    # 全部落入诱饵；这与“隐藏 C2 端点、只让已知 SNI 生效”的目标一致。
    # 复验方式：用 `openssl s_client -connect 127.0.0.1:<LISTEN_PORT> -servername <ALLOWED_SNI>`
    # 与另一个 `-servername <DECOY_SNI>` 对照，确认前者连到 C2 后端证书、后者连到诱饵证书。
    # 注意 openssl s_client 默认仍会校验证书链；靶场用自签证书时加 -CAfile 指向测试 CA，
    # 不要为了看一眼结果而长期使用 -k/不校验，否则无法观察证书链/SNI 不一致。
    # map 被 nginx 用作 stream 变量求值，不会因为日志未启用就不生效；转发路径始终依赖它。
    # 若某次维护临时把 default 指向 c2_upstream，测试后必须恢复并 grep 确认，避免未知 SNI 泄漏。
```
条件：见卡头前提；`<ALLOWED_SNI>` 与 `<DECOY_SNI>` 为 `.test` 占位域名且互不相同；`<DNS_SERVER>` 仅在变量/上游含主机名时实际使用，靶场用本地 DNS 或模拟服务；不要在本段使用通配键或把未知 SNI 映射到 `c2_upstream`。
检测/噪声：本段为纯配置声明；运行期每条进入 `server` 的会话经 map 选择上游，命中结果体现在访问日志 `sni_class` 与 `upstream` 字段，不产生独立系统事件；未知与空 SNI 的探测表现为 `unknown`/`empty` 且 `upstream` 指向诱饵后端。

### 3. `c2_upstream` 与 `decoy_upstream` 上游组

本段用 `upstream c2_upstream` 与 `upstream decoy_upstream` 定义两个后端组：`c2_upstream` 的 `server <C2_UPSTREAM>` 只在 `<ALLOWED_SNI>` 命中时被 `proxy_pass $backend` 引用，`decoy_upstream` 的 `server <DECOY_UPSTREAM>` 承接 `<DECOY_SNI>` 与全部兜底流量。`server` 地址在启动时解析一次，`max_fails`/`fail_timeout` 提供被动失败标记；`stream` 四层代理不做 HTTP 式上游连接复用，每条客户端会话对应 nginx 到上游的一条独立 TCP 连接。`upstream` 组名只在本文件内部使用，不应与另一上游组重名；TLS 透传下上游证书由客户端校验，重定向器只负责 TCP 连接与字节转发。

```nginx
# ===== nginx.conf 第 3/7 段：C2 与诱饵上游 upstream 定义 =====

    # C2 上游组：只会被 <ALLOWED_SNI> 的 map 结果引用；上游本身必须提供与
    # <ALLOWED_SNI> 匹配的测试证书（或客户端信任的自签链），因为 TLS 在这里是透传，
    # 客户端直接与 C2 上游完成握手，本重定向器不提供也不校验证书。
    upstream c2_upstream {
        # 单节点靶场入口：<C2_UPSTREAM> 写 IP:端口 或主机名:端口，默认 127.0.0.1:8443；
        # 地址在启动时解析一次，不能在该指令内使用变量；IPv6 字面量写 [::1]:8443。
        # 不要在地址前加 http://、https:// 或 ssl 之类参数，stream upstream 只接受 TCP 地址。
        server <C2_UPSTREAM> max_fails=3 fail_timeout=10s;
        # 单节点没有可切换的下一台；增加第二节点时两台后端都要覆盖同一 SNI 证书，
        # 否则客户端在切换后看到证书名不匹配，检测侧可据此发现内部故障切换策略。
        # max_fails/fail_timeout 只在配置了多台 server 时有实际摘除意义；单节点下
        # 连接失败仍直接让当前会话以 502/504 结束，不会自动改投到 decoy_upstream。
        # 开源版只有被动失败统计，没有主动健康检查；不要把 fail_timeout 设得过短，
        # 否则一次偶发连接失败会让后续会话在窗口内直接被标记失败。
        # stream 四层代理不存在 HTTP 式上游 keepalive 连接池：每条客户端会话对应
        # nginx 到上游的一条独立 TCP 连接，会话结束即关闭，后端看到的是新的 TLS 握手。
        # 这是 TLS 透传所必需的：复用 TCP 连接会让不同客户端的 TLS 会话串线。
    }

    # 诱饵上游组：承载 <DECOY_SNI>、未知 SNI 与缺失 SNI 的流量。
    # 诱饵站应是与允许域名无关的自建静态站点（靶场默认 127.0.0.1:9443），
    # 只暴露普通页面；不要把诱饵上游指回本机同一监听端口，否则形成转发环路。
    upstream decoy_upstream {
        # 单节点靶场入口；端口默认 9443，避免与 C2 测试服务的 8443 混用。
        # 诱饵地址同样在启动时解析；若写主机名，启动前需保证本地解析可用。
        server <DECOY_UPSTREAM> max_fails=3 fail_timeout=10s;
        # 诱饵后端返回的证书应与 <DECOY_SNI> 匹配；若诱饵只为展示普通站点，
        # 探针用未知 SNI 访问时会看到与期望域名不同的证书，这属于诱饵仿真特征。
        # 诱饵组不承载业务长轮询，失败后由客户端/扫描器自行重连，不配置任何重试。
        # 需要多台诱饵节点时按 server 行逐条添加，保持组名 decoy_upstream 不变。
    }

    # 命名约定：map 的值只写组名 c2_upstream / decoy_upstream，proxy_pass $backend
    # 先按组名查表，再使用组内的 server 与失败统计；不要在两个 upstream 组中复用同名。
    # 快速核对：渲染后用 nginx -T 查看最终配置，确认 map 右侧的两个值与两个 upstream
    # 组名逐字一致；拼写错误不会在 nginx -t 报错，而会在会话建立时解析失败。
    # 可观测性：访问日志的 $upstream_addr 会展开为实际连接的后端 IP:端口，
    # 这正是检测“允许 SNI 才转发 C2、未知 SNI 落诱饵”的判据字段。
    # 若后端有多个地址，$upstream_addr 可能包含尝试过的地址列表，按靶场单节点时
    # 只有一个值；检测解析时应将其作为字符串记录，而不是假定一定是单个 IP:port。
    # 失败分支：上游不可达时该会话 status=502/504，error_log 记录 connect() failed 或
    # upstream timed out；nginx 不会回退到另一个上游组，避免未知 SNI 意外进入 C2。
    # 若 <C2_UPSTREAM>/<DECOY_UPSTREAM> 使用主机名而非 IP 字面量，启动解析失败会让
    # nginx 启动或 reload 报 host not found；此时需要先核对本地解析或使用 IP 字面量。
    # 备用节点写法示例（默认注释，靶场单节点无需启用；启用时每台都要备同一 SNI 证书）：
    # upstream c2_upstream { server 127.0.0.1:8443; server 127.0.0.1:8543 backup; }
```
条件：见卡头前提；`<C2_UPSTREAM>` 与 `<DECOY_UPSTREAM>` 为回环或隔离网段的自建测试 TLS 服务地址，二者不得指向本监听形成环路，也不得写真实主机；若填写主机名，需保证启动时可解析或在第 2 段 `resolver` 覆盖的运行期路径内使用；`server` 地址只写 `host:port`/`IP:port`，不加协议前缀。
检测/噪声：运行期连接失败会在 `error_log` 出现 `connect() failed` 或 `upstream timed out`，会话日志 `status=502/504`、`rc=2`；`$upstream_addr` 暴露实际落点（C2 或诱饵端口），可用于核对“允许 SNI 才到 C2、其余到诱饵”；stream 每条会话独立建连，日志中出现到后端的重复连接属于会话行为而非连接池复用。

### 4. 状态码归类与 SNI 分类日志辅助 map

本段提供两个只读日志辅助 `map`：`map $status $stream_rc` 把 stream 会话状态归到 D02 第 5.1 节的 `rc` 0–4 分类，`map $ssl_preread_server_name $sni_class` 把 SNI 归为 `allowed`、`decoy`、`unknown`、`empty` 四类。两者不改变 `proxy_pass $backend` 的转发决策，只服务于 JSONL 访问日志与检测聚合；空 SNI 在日志中通常输出 `"-"`，归入 `empty` 可把无 SNI/非 TLS 扫描与发错 SNI 的定向探测区分开。

```nginx
# ===== nginx.conf 第 4/7 段：状态码归类与 SNI 分类日志辅助 map =====

    # stream 会话状态 $status 是 nginx 四层内部状态，不是 HTTP 响应码：
    # 200 表示会话正常结束，400 表示客户端数据未在 preread/读取时间内完成，
    # 502/503/504 表示上游连接失败、不可用或超时。下列 map 把 $status 归到
    # D02 第 5.1 节的 rc 分类值，供 JSON Lines 访问日志的 rc 字段使用；
    # 该 map 只影响日志，不改变 proxy_pass 的分流路径与上游组选择。
    map $status $stream_rc {
        default  2;   # 未列出状态按网络/远端不可用类记录，便于聚合与告警
        200      0;   # 会话正常建立并结束
        400      1;   # 预读超时、缺少 ClientHello 或客户端数据格式错误
        401      4;   # 预留：接入访问控制返回鉴权类状态时记录
        403      4;   # 预留：访问控制拒绝类状态
        502      2;   # 无法连接上游或上游提前关闭
        503      2;   # 上游组无可用节点或 worker 资源不足
        504      2;   # 连接或会话超过 proxy_connect_timeout / proxy_timeout
    }

    # 映射依据：nginx stream 的 $status 取值集合随版本略有差异，未列出的 5xx
    # 一律由 default 归 2，保证访问日志 rc 始终落在 D02 允许的 0–4 范围内。
    # 如果后续新增自定义状态，应在这里补一行，而不是在日志格式里写表达式；
    # 修改后需重新 nginx -t，确认 map 的值仍为数字字面量而非未加引号的变量。

    # SNI 分类：仅用于访问日志字段 sni_class 与检测聚合，不参与 proxy_pass 决策。
    # 空字符串单独归类为 empty，用来把“未发 SNI 或非 TLS”的流量与“发错 SNI”的流量分开。
    # 键的顺序不影响精确匹配，default 仍是兜底；空串键要写成 ""，不能用空格代替。
    # 分类值保持小写短词，避免 JSONL 中混入自由文本影响统计与规则匹配。
    map $ssl_preread_server_name $sni_class {
        <ALLOWED_SNI>    allowed;
        <DECOY_SNI>      decoy;
        default          unknown;
        ""               empty;
    }

    # 说明：map 结果为空串的变量在 nginx 日志里默认显示为 "-"；
    # 读取 JSONL 时按字符串处理，不要把它当成 JSON null。
    # 检测规则可用 sni_class 区分定向探测（unknown/decoy）与无 SNI 扫描（empty），
    # 也可与应用层允许域名清单比对，发现未知 SNI 持续命中诱饵的探测序列。
    # 诱饵 SNI 本应表现为 decoy 并落诱饵上游；若日志中 decoy 落入 C2 上游，应按配置
    # 漂移或人为改表排查，而不是当成正常业务流量处理。
    # 该段所有变量都在会话结束时求值，不缓存到跨会话状态，不引入线程安全问题。
    # map 定义放在 server 之前只为阅读顺序；nginx 配置解析不要求 map 先于引用出现。
    # 若后续改名 sni_class 的键，必须同步修改检测规则与日志解析脚本，避免空值统计。
    # 日志采样与聚合建议：以 sni_class 和 upstream 两列做交叉表，正常状态下应只有
    # allowed→c2_upstream、decoy→decoy_upstream、unknown→decoy_upstream、empty→decoy_upstream
    # 四类组合；出现 allowed→decoy_upstream 说明 map/上游组配置漂移或后端主动拒绝；
    # 出现 unknown→c2_upstream 则说明有未登记的允许规则或日志字段被错误替换，应立即回滚配置。
    # 该交叉表不依赖客户端 HTTP 内容，适合在无法解密 TLS 的检测点上作为低噪声判据。
    # 对 rc 的统计可按时间窗口计算：大量 rc=1 多为扫描/探活或预读超时，大量 rc=2 说明上游
    # 不可达或超时；rc=0 占绝大多数且 allowed 占比稳定时更接近正常轮询基线。
    # 注意 `$status` 的具体取值集合以实际 nginx 版本为准；若版本返回未列出的值，日志仍会
    # 由 default 归到 2，不影响 JSON 结构与聚合，但应通过版本核对后再调整映射表。
    # 该段不写访问日志：任何 log 变量仅被第 5 段的 log_format 引用，避免隐式副作用。
    # 如果未来把 session_id/task_id 接入业务上下文，需要另写 D03/D04 层解析；本卡保持透传
    # 定位，不尝试从加密载荷中提取业务字段，也不对日志中的 SNI 做任何改写。
    # 修改任一 map 后，跑一次第 6 段之后的实际会话并核对 sni_class 与 upstream 的对应关系。
    # 维护建议：把 map $status $stream_rc 与 nginx 官方文档的 stream 状态说明一起备份；
    # 升级 nginx 后先用测试会话覆盖 200/400/502/503/504 五类状态，再确认映射仍正确。
    # 若发现日志中出现 rc=0 但 status 非 200，优先检查是否在 map 中新增了条目或覆盖顺序错误。
    # 若需要区分更多失败类型，可继续在 map 中增加 status 到 rc 的显式映射，但 rc 仍限 0–4；
    # 不要为了细分错误而把 rc 改成非 D02 数值，细节应放在 status 与 error_log 中。
    # 若把同一份模板用于多实例靶场，建议在采集侧按实例/日志文件打标签，而不要改字段名；
    # 本卡保持 component 与 event 固定，方便同一套规则跨实例复用。
```
条件：见卡头前提；`$status` 仅在会话结束时产生，未知状态按 `default 2` 归类；map 键与 `<ALLOWED_SNI>`、`<DECOY_SNI>` 的渲染值保持一致；本段不需要额外模块，属于 `ngx_stream_map_module`。
检测/噪声：无独立网络行为，随主流程（每条 stream 会话结束）触发；输出仅为访问日志的 `rc`、`sni_class` 字段，不写明文载荷与证书内容；分类结果本身由 nginx 日志产生，不是系统遥测事件。

### 5. JSON Lines 访问日志格式与输出

本段定义 `log_format sni_redirector escape=json`，把 D02 固定字段 `ts`/`level`/`component`/`event`/`session_id`/`task_id`/`rc`/`msg` 与本卡声明的扩展字段 `remote_addr`/`sni`/`sni_class`/`protocol`/`alpn`/`upstream`/`status`/`bytes_sent`/`session_time` 拼成单行 JSON，并用 `access_log <LOG_FILE> sni_redirector` 输出。`escape=json` 负责转义变量中的引号与控制字符，`buffer`/`flush` 控制写盘批量；`$time_iso8601` 为秒级 ISO 8601，`$session_time` 为秒浮点，入库时再归一化成 D02 的 UTC 毫秒 `ts` 与 `duration_ms`。

```nginx
# ===== nginx.conf 第 5/7 段：JSON Lines 访问日志格式与输出 =====

    # 访问日志写成 JSON Lines：每行一个 JSON 对象，字段名对齐 D02 第 4 节固定字段，
    # 另加本卡扩展字段 sni、sni_class、protocol、alpn、upstream、status、
    # bytes_sent、session_time；escape=json 会转义变量中的引号、反斜杠与控制字符。
    # 限制说明：stream 层看不到 HTTP 路径、Host、User-Agent，也不看 TLS 证书与明文。
    log_format sni_redirector escape=json
        '{'
        '"ts":"$time_iso8601",'
        '"level":"INFO",'
        '"component":"sni-redirector",'
        '"event":"stream.session",'
        '"session_id":"",'
        '"task_id":"",'
        '"rc":$stream_rc,'
        '"msg":"stream session closed",'
        '"remote_addr":"$remote_addr:$remote_port",'
        '"sni":"$ssl_preread_server_name",'
        '"sni_class":"$sni_class",'
        '"protocol":"$ssl_preread_protocol",'
        '"alpn":"$ssl_preread_alpn_protocols",'
        '"upstream":"$upstream_addr",'
        '"status":$status,'
        '"bytes_sent":$bytes_sent,'
        '"session_time":$session_time'
        '}';

    # 输出位置由 <LOG_FILE> 指定（D02 占位符，示例 /tmp/nginx-test/logs/sni_redirector.jsonl）；
    # buffer 与 flush 降低高并发写放大，进程异常退出最多丢失一个 flush 周期的日志。
    # 文件目录须对 worker 可写；日志轮转后执行 nginx -s reopen 重新打开，不在日志中写密钥。
    access_log <LOG_FILE> sni_redirector buffer=32k flush=5s;

    # 字段口径：$time_iso8601 为秒级 ISO 8601 且带时区偏移，入库时归一化为 D02 的 UTC
    # 毫秒 Z 形式；$session_time 单位为秒（可含小数），检测入库时换算为 duration_ms；
    # $ssl_preread_protocol、$ssl_preread_alpn_protocols 为空时显示 "-"，表示未读到对应扩展。
    # level 固定 INFO、msg 固定短句：成功/失败看 rc、status 与 upstream，详细错误关联 error_log。
    # $upstream_addr 在连接上游前失败时也可能为 "-"，读取时应按字符串处理而非直接解析端口。
    # session_id 与 task_id 留空串：本卡只做传输层分流，不解析 D03/D04 业务信封或任务上下文。
    # 日志仅保存可迁移的判读字段：SNI 文本、分类、协议/ALPN、落点上游、状态、字节与秒级耗时。
    # 不要在此加入请求体、TLS 密钥或客户端证书；需要证书与 JA3/JA4 时改在旁路采集。
    # 该格式与 D02 固定字段同名但由 nginx 直接输出，采集端应按同一 schema 校验后入库。
    # 如日志文件被轮转，先重命名再 nginx -s reopen；不要让 buffer 与外部截断同时操作同一文件。
    # 敏感信息处理：remote_addr 含客户端 IP，仅靶场保留，外传前按组织要求脱敏或聚合。
    # 日志采集接入时建议：
    #   1) 使用 JSON 解析器逐行解析，不做多行合并；单行超过 4 KiB 视为异常并截断告警。
    #   2) 将 ts 从带偏移的 ISO 8601 转为 UTC 毫秒 Z，并把 session_time 换算为 duration_ms，
    #      同时保留原始 session_time 以便对照 nginx 文档；
    #   3) 把 sni 统一转小写做聚合键，但保留原始值用于大小写/尾点异常检测；
    #   4) 把 upstream 与配置期望的 <C2_UPSTREAM>/<DECOY_UPSTREAM> 比对，而非仅靠 sni_class；
    #   5) 不要把 "-" 解析为 null 或 0，空字段表示未读到/未产生该变量，需与真实数值区分。
    # 日志格式中不记录 `$hostname`、`$pid` 等主机/进程标识，避免把单机环境信息带入导出；
    # 需要排障时由调用方在日志文件名、采集标签或 error_log 关联中补充本地上下文。
    # 因为 escape=json 会转义控制字符，SNI 中出现非法字符时日志仍保持单行 JSON，
    # 下游解析不会因为换行注入而破坏结构；仍建议检测规则对 sni 长度与字符集做白名单校验。
    # 若为降低日志量而只想记录部分会话，官方 stream access_log 支持 `if=` 条件参数，
    # 但本卡默认全量记录以便核对分流；开启采样前应确认不丢失 allowed→c2 的关键样本。
    # 切勿把 access_log 指向 `/dev/stdout` 之类与其他输出混流的路径，除非采集容器有明确约定。
    # 日志格式中所有变量均来自 nginx 预读或连接元数据，不包含后端返回的业务数据。
    # 兼容性提示：$ssl_preread_protocol 与 $ssl_preread_alpn_protocols 依赖
    # ngx_stream_ssl_preread_module 且需要 nginx 1.15.2/1.13.10 以上；本卡基线 1.24+ 满足。
    # 若目标机的更老版本缺少其中某个变量，nginx -t 会报 unknown variable，应先升级 nginx
    # 或按版本从 log_format 中移除该字段，不能保留未知变量硬启动。
    # $time_iso8601 与 $time_local 不带毫秒；若需要毫秒级关联，可在采集端结合 $msec 扩展字段，
    # 但本卡 JSONL 保持 D02 声明的字段集，不额外增加时间字段以免同一事件出现双时间源。
    # JSON 字符串字段中的 "/" 不需要转义；escape=json 会处理必须转义的字符，保持行合法。
    # 字段顺序固定为 ts/level/component/event/session_id/task_id/rc/msg 后接扩展字段，
    # 便于人工阅读与按前缀进行简单检索；JSON 解析器本身不依赖键顺序。
    # 日志文件编码为 UTF-8 无 BOM；不要用支持 BOM 的编辑器回写，否则首行 JSON 解析失败。
    # 文件权限：由 worker 账户创建时通常遵循 umask，建议将目录设为仅实验用户可访问，
    # 避免其他本地用户读取 SNI 与客户端地址；轮转创建的新文件需保持同等权限。
    # 若采集代理与 nginx 同机读取，使用只读文件权限或受控组权限，不要开放全局可写。
    # 不要把日志字段用于计费或审计不可否认证据：它依赖客户端可伪造的 SNI 与源地址，
    # 只能作为网络侧观测之一，需与上游日志、旁路抓包和主机进程日志交叉验证。
    # 事件命名与固定字段与 D02 第 4 节一致，扩展字段在配置小节已声明，不再另设字段表。
```
条件：见卡头前提；worker 对 `<LOG_FILE>` 所在目录有写权限；日志文件仅当前实验用户可读，测试后删除或脱敏归档；日志模板不使用 `envsubst` 渲染，避免误替换 `$ssl_preread_server_name` 等变量。
检测/噪声：每条会话产生一行 JSONL，含客户端 `remote_addr`、SNI、命中上游、状态、字节数与耗时，是防守侧判断分流命中的主字段；stream 日志看不到证书链、HTTP 路径与 UA，不能单独据此判断解密内容或业务动作；正常探针、健康检查与扫描同样会写日志，属预期噪声。

### 6. `server` 监听、`ssl_preread` 与按变量 `proxy_pass`

本段开启唯一的 `server` 入口并放置清单行要求的核心五条：`listen <LISTEN_PORT>` 绑定端口、`ssl_preread on` 只预读 ClientHello、`proxy_pass $backend` 按第 2 段结果转发、`proxy_connect_timeout 3s` 限制到上游的 TCP 建连、`proxy_timeout 10m` 限制会话最长存活时间。server 内不配置任何 `ssl_certificate`/`ssl_certificate_key`，不终止 TLS；443 绑定需 root 或 `CAP_NET_BIND_SERVICE`，端口被同机服务占用或权限不足时，启动/reload 会在 `error_log` 记录 `bind() ... failed`，而 `nginx -t` 只检查语法不检查端口占用。

```nginx
# ===== nginx.conf 第 6/7 段：server 监听、ssl_preread 与按变量 proxy_pass =====

    # 唯一的四层入口 server：监听 <LISTEN_PORT>（默认 443），不在本块配置 ssl_certificate
    # 或 ssl_certificate_key；TLS 由客户端与上游端到端完成，本机只做 TCP 中继与 SNI 预读。
    # 与 http 上下文的 listen 443 ssl 互斥：同一地址端口不能同时由 http 与 stream 监听。
    server {
        # 绑定所有 IPv4 地址的 <LISTEN_PORT>；Linux 上绑定 443 需 root 或 CAP_NET_BIND_SERVICE。
        # backlog 控制半连接队列；不要把 http 的 listen 443 ssl 与本 listen 放在同一端口。
        # 如需 IPv6，另行增加 listen [::]:<LISTEN_PORT>; 并同步防火墙规则后再测试。
        # 非特权靶场可把 <LISTEN_PORT> 改为 8443 等 ≥1024 端口，同时修改客户端连接端口。
        listen <LISTEN_PORT> backlog=4096;

        # 启用 ngx_stream_ssl_preread_module：只解析 ClientHello 中的 server_name 扩展、
        # 支持的协议版本与 ALPN，不进行 TLS 解密/加密；预读超时或读不到 SNI 时变量为空。
        ssl_preread on;

        # 按第 2 段 map 的结果选择上游组：$backend 取 c2_upstream 或 decoy_upstream。
        # proxy_pass 带变量时每次会话解析变量值；只有当 SNI 精确等于 <ALLOWED_SNI> 才到 C2。
        proxy_pass $backend;

        # 建立到上游 TCP 连接的超时：后端未监听、路由不可达或防火墙丢弃时 3s 内失败，
        # 避免扫描连接长时间占用 worker；连接失败记 status=502 并在 error_log 写明原因。
        proxy_connect_timeout 3s;

        # 已建立会话的最长存活时间：10m 覆盖长轮询与周期信标；到期后 nginx 主动关闭两端，
        # 客户端需重新建立 TCP 与 TLS；这不是 HTTP 超时响应，日志记会话状态与 session_time。
        proxy_timeout 10m;

        # 补充说明：以上 listen、ssl_preread、proxy_pass、proxy_connect_timeout、
        # proxy_timeout 是清单行要求的五条核心配置；第 7 段只补充缓冲、保活与闭合。
        # 不为 ssl_preread 配置证书：一旦写成 ssl_certificate/ssl_certificate_key 与 ssl on，
        # 语义会变成在重定向器终止 TLS，与“透传、本机不持私钥”的目标相反，且需要 stream_ssl 模块。
        # 预读失败的行为：客户端连上后 5s 内不发 ClientHello，preread_timeout 触发断开并记 400；
        # 该连接不会建立上游连接，因此日志中 upstream 可能为 "-"，rc=1，sni_class=empty。
        # 长会话行为：proxy_timeout 10m 到期关闭连接属于正常生命周期；客户端应按信标/轮询周期重连。
        # 为什么不在 server 内放 http 指令：stream 与 http 是两个独立上下文，`location`、
        # `proxy_set_header`、`ssl_certificate` 等 http 指令在这里都是未知指令，会导致 nginx -t 失败。
        # 为什么 listen 只写地址端口：stream 默认使用 TCP；UDP 需显式加 udp 参数，本卡只做 TCP TLS。
        # 监听端口与上游端口关系：<LISTEN_PORT> 是客户端入口，<C2_UPSTREAM>/<DECOY_UPSTREAM>
        # 是上游目标端口，三者不能互相指回同一监听（否则会话会无限转发或快速耗尽连接）。
        # 连接来源与并发：每条客户端连接占用一个 worker 连接槽和一个上游连接；客户端断开后
        # nginx 会关闭对应上游连接，日志在会话结束时写一行，不要在连接建立时就假设已命中上游。
        # 预读所需数据：nginx 只读取 TLS 记录头部和 ClientHello，不会把应用数据读入内存后转发；
        # 因此大响应体、长轮询与流式传输都按中继路径透传，不在 stream 层缓存业务内容。
        # 会话结束原因：client 关闭、上游关闭、proxy_timeout 或 proxy_connect_timeout/错误；
        # 访问日志只给状态与耗时，具体 errno/原因在 error_log，两者按时间窗与源地址关联。
        # 端口绑定时机：`nginx -t` 不实际绑定端口，启动或 reload 才绑定；修改端口后先看 error_log。
        # 验证监听：`ss -lntp` 可看到 nginx worker 持有 <LISTEN_PORT> 与到上游的已建立连接，
        # 扫描期间会出现大量短连接，测试后通过停止临时实例回收，不要用 kill -9 残留半开连接。
        # 透传端到端含义：客户端与后端的 TLS 握手消息、证书、应用记录都经过本机 TCP 中继，
        # nginx 不替换证书、不改写 SNI、不注入 ALPN；上游测试服务看到的 TCP 对端是 nginx 地址，
        # 若需要把原始客户端地址传给后端，必须另启用 PROXY protocol 并让后端支持解析，本卡未启用。
        # 因此排查时“后端日志里的 remote_addr”是重定向器地址，而 stream 访问日志的 remote_addr
        # 才是原始客户端地址；两者按时间与 upstream 映射关联，不要误把 nginx 地址当成真实来源。
        # SNI 与证书关系：nginx 只读 ClientHello 的 SNI 做路由；最终客户端校验的是后端证书，
        # 若客户端以 <ALLOWED_SNI> 连接却收到不含该名的后端证书，会在客户端侧报错而不会在
        # nginx 日志体现为 TLS 错误；这属于透传架构的预期观测边界，不要期待 nginx 报 SAN 错。
        # 半关闭处理：TCP 一方 FIN 后 nginx 默认等待另一方向结束；不要在未确认业务行为前
        # 随意启用半关闭相关选项，以免长轮询关闭顺序改变影响日志 session_time 基线。
        # 并发长连接：若大量客户端长时间保持到 C2 的 10m 会话，按连接数核对 worker_connections
        # 与后端测试服务最大连接数；连接不足时新会话会得到 503/关闭，不应误判为分流规则异常。
        # 访问控制留白：本卡不在 server 内启用 allow/deny 或 limit_conn，保持代码最小、便于审计；
        # 需要收紧来源网段时在隔离靶场另行启用并记录变更，清理时恢复本模板。
        # 修改任何 server 指令后请重新核对：listen 未被重复、ssl_preread 仍为 on、
        # proxy_pass 仍是 $backend（不是固定 c2_upstream），三条同时成立才算保持本卡语义。
        # 日志与透传边界补充：stream access log 的 sni 与 upstream 只能证明转发落点，
        # 不能证明客户端与后端 TLS 握手成功；握手失败也会产生一条会话记录，
        # 必须结合客户端错误、上游日志或旁路抓包判断证书链/SNI 一致性。
        # 若日志量大需裁剪，优先缩短保留周期与按源聚合，不要删除 sni/upstream 字段，
        # 也不要改成缩写字段名，以免与 D02 字段表和检测规则口径不一致。
        # 字段中的 `-` 表示变量不存在或为空（如无 SNI、无协议/ALPN、未连上上游），
        # 采集端统一按字符串处理，不要将 `-` 强转成 IP、端口或数字。
        # 上游看到的 TCP 源地址是 nginx 本机地址；原始客户端地址只在 stream 日志的
        # remote_addr 中出现，除非另启用并解析 PROXY protocol，本卡未启用。
        # 排查顺序建议：先看 error_log 是否有 bind/上游/DNS 错误，再看 stream 日志的
        # sni_class 与 upstream 配对，最后用客户端 openssl s_client/curl 确认证书与握手结果。
        # 不要在 server 内写 return 或 HTTP 错误页：stream 上下文没有 HTTP 语义，
        # 失败统一表现为会话关闭/状态记录，客户端看到的不是 nginx 生成的 HTTP 响应。
        # 校验脚本可在 nginx -t 后检查三个不变量：ssl_preread on 存在、proxy_pass $backend 存在、
        # server 内无 ssl_certificate；三者缺一说明配置已偏离本卡“只预读不终止”的目标。
```
条件：见卡头前提；`<LISTEN_PORT>` 未被同机 `http` 监听或其他进程占用；`nginx -V` 显示已编译 `--with-stream` 与 `--with-stream_ssl_preread_module`；非特权验证可改用 8443 等高端口并同步清理防火墙；本段末尾不闭合 `server`，由第 7 段闭合。
检测/噪声：每条入站 TCP 连接在预读阶段读出 SNI/协议/ALPN 并选择上游，访问日志记录 `sni`、`protocol`、`alpn`、`upstream`；未发 SNI、非 TLS 或预读超时落 `default` 诱饵上游，日志表现为 `sni_class=empty` 或 `unknown` 且 `upstream` 指向诱饵；绑定失败与端口冲突在 `error_log` 可见。

### 7. 缓冲、保活、可选对照与块闭合

本段补充 `preread_buffer_size`、`proxy_buffer_size`、`tcp_nodelay`、`proxy_socket_keepalive` 与注释形式的可选访问控制，说明把 map 值直接写成 `host:port` 时依赖 `resolver` 的对照写法，并闭合 `server` 与 `stream`。这些参数只影响 ClientHello 预读缓冲、中继缓冲、TCP 时延与空闲连接回收，不改变 `proxy_pass $backend` 的分流规则；未知 SNI 仍只落诱饵上游，不会回退到 C2。

```nginx
# ===== nginx.conf 第 7/7 段：会话缓冲、保活、可选对照与闭合 =====

        # 预读缓冲大小：ssl_preread 需要在缓冲内放下 ClientHello；默认 16k，
        # 扩展较多（大密钥共享、多 ALPN、大票据）的 ClientHello 也能完整读取 SNI 与协议版本。
        # 调小可能让 ClientHello 截断导致 SNI 读不到而落 default，先保持 16k 做基线。
        preread_buffer_size 16k;

        # 单方向中继缓冲区大小；TLS 透传下只是 TCP 流缓冲，不缓存或解析应用层帧。
        # 该值不改变 TLS 记录大小或消息边界，只影响 nginx 读写 socket 的块大小。
        proxy_buffer_size 16k;

        # 关闭 Nagle 算法；TLS 握手与长轮询控制帧都是小包交互，及时发送降低握手延迟。
        # 它只影响 TCP 发送时机，不改变日志中的 sni、upstream 或状态字段。
        tcp_nodelay on;

        # 对空闲的上游/客户端连接启用 TCP keepalive，及时发现对端消失并释放 worker 连接。
        # keepalive 探测间隔与次数由操作系统 socket 参数决定，不写入应用日志。
        proxy_socket_keepalive on;

        # 不在本卡设置 proxy_next_upstream 或重试逻辑：单节点没有“下一台”；
        # 若以后在 upstream 增加备用节点，要确保备节点证书同样覆盖 <ALLOWED_SNI>，
        # 否则客户端在切换后会看到证书名不匹配，检测侧可据此发现内部切换策略。
        # 连接失败/超时的会话分别记录 status=502/504、rc=2；error_log 保留具体错误行。
        # 若上游持续不可用，日志表现为 allowed SNI 反复配 status=502/504，而诱饵上游仍 200；
        # 这种“允许 SNI 命中但上游失败”的对比能帮助区分后端故障与主动探测。

        # TLS 透传的观测边界：本 server 不终结 TLS，因此看不到叶证书 SAN、证书链与
        # JA3/JA4 指纹；这些字段要在客户端、上游测试服务或旁路 Zeek/抓包按同五元组关联。
        # 访问日志只记录 SNI 文本、预读协议版本、ALPN、目标 upstream 与字节数，不记录加密内容。
        # 若检测端需要证书链比对，应在旁路从 ServerHello/Certificate 消息提取，或在上游
        # 测试服务侧打印收到的 SNI 与出示证书的 SAN，再与 stream 日志的 session 时间对齐。

        # 可选访问控制需额外的 stream 模块（如 limit_conn），不在本卡前提内，保留为注释；
        # 启用前先核对 nginx -V 含对应模块，并避免白名单误配成允许任意 SNI 进入 C2：
        # limit_conn perip 20;
        # allow 127.0.0.1;
        # deny all;

        # 以下是“变量直接含主机名”的对照写法，默认保持注释不启用，仅用于理解 resolver：
        # 若把分流表改成把 <ALLOWED_SNI> 映射到主机名形式的 <C2_UPSTREAM>，则 $backend
        # 在运行期含主机名，nginx 必须依赖第 2 段 resolver；否则首条会话会报
        # no resolver defined to resolve ...。上游组写法不需要在变量中解析主机名。
        #
        # map $ssl_preread_server_name $direct_backend {
        #     <ALLOWED_SNI>      <C2_UPSTREAM>;
        #     <DECOY_SNI>        <DECOY_UPSTREAM>;
        #     default            <DECOY_UPSTREAM>;
        # }
        #
        # 若启用该对照，需要把上面的 proxy_pass 改为 proxy_pass $direct_backend;，
        # 并确认 <DNS_SERVER> 在隔离靶场可解析对应主机名；测试完恢复本卡默认配置。

        # 运维提示（仅靶场演练）：每次改配置先 nginx -t 再 nginx -s reload；
        # reload 只重读配置，不主动断开已有长会话；验证用 curl --resolve 指向回环地址。
        # 不要把本文件渲染结果、<LOG_FILE> 或任何测试证书提交到仓库；测试后按卡片清理。
        # 变更审查清单：确认 map 中只有 <ALLOWED_SNI> 指向 c2_upstream；确认 server 内没有
        # ssl_certificate/ssl_certificate_key；确认 proxy_pass 仍是 $backend 而非固定写死 C2；
        # 确认 log_format 仍输出 sni 与 upstream（缺失会让检测失去分流判据）；确认没有打开
        # 未预期的 allow/deny 或重试配置把未知 SNI 引到 C2；确认 `<LOG_FILE>` 路径受控。
        # 自检失败回滚：保留修改前的渲染文件与配置备份；若新配置 nginx -t 失败，直接恢复旧文件
        # 后重新测试，不要带着语法错误 reload；若运行期发现分流异常，先停止临时实例再分析日志。
        # 版本差异：`nginx -T` 输出最终合并配置，可用来核对条件编译模块与 include 结果；
        # 若发行版把本文件 include 进已有 nginx.conf，应确认 include 位于 `stream` 上下文的
        # 同级位置，而不是被误放进 http 块导致未知指令；本卡模板本身是完整顶层文件。
        # 资源清理顺序：先停临时 nginx，确认端口与上游连接释放；再停自建后端测试服务；
        # 最后删除日志、临时证书与渲染文件，避免下一次测试复用上一次的监听或日志内容。
        # 可选速率限制（未启用）：stream proxy 模块的 proxy_download_rate/proxy_upload_rate
        # 可按字节/秒限制单会话带宽，但会影响长轮询与上传，仅作为检测/仿真调参参考保留注释：
        # proxy_download_rate 10m;
        # proxy_upload_rate 10m;
        # 本卡不启用这些限速：限速本身不改变 map 分流，但会让 bytes_sent/session_time 分布变化，
        # 在建立基线前启用会让“短连接扫描”阈值失真，应先用默认不限速配置完成基线采集。
    }  # 结束 server（第 6–7 段）

}  # 结束 stream 上下文（第 1–7 段），文件末尾不要追加未闭合的 http 块
```
条件：见卡头前提；可选 `limit_conn`/`allow`/`deny` 与 `$direct_backend` 对照默认注释未启用，启用前核对模块与 DNS 解析并重新 `nginx -t`；`stream` 块闭合前不要再追加第二个同端口 `listen`；`preread_buffer_size` 若调小，须用实际客户端 ClientHello 复测 SNI 仍可读取。
检测/噪声：`tcp_nodelay`、`proxy_socket_keepalive` 与缓冲参数只影响连接建立/关闭时序与预读完整性，不改变分流结果；TLS 透传时证书链/SNI 不一致、JA3/JA4 需在客户端、上游或旁路流量观测，nginx 侧仅能由 `error_log` 的 `upstream timed out`、`connect() failed`、`no resolver defined` 与会话日志的 `status`/`session_time` 佐证。

## 预期行为与失败分支

正常链路：客户端连接 `<LISTEN_PORT>` 并发送 ClientHello（SNI=`<ALLOWED_SNI>`）→ nginx 的 `ssl_preread on` 读取 SNI 与协议/ALPN → `map` 命中 `c2_upstream` → `proxy_pass $backend` 建立到 `<C2_UPSTREAM>` 的 TCP 连接并双向透传 TLS 字节 → 客户端直接与 C2 后端完成 TLS 握手并按 `<ALLOWED_SNI>` 校验证书 → 会话结束后 `access_log` 写入 `sni=<ALLOWED_SNI>`、`sni_class=allowed`、`upstream=<C2_UPSTREAM>`、`status=200`、`rc=0`。重定向器不参与 TLS 密钥协商、不持有任何私钥，所有加密流量在重定向器上保持密文。

| 情况 | 行为与结果 | 排查与处理 |
| --- | --- | --- |
| `nginx -t` 通过（配置正确） | `nginx -t -c /tmp/nginx.conf -p /tmp/nginx-test/` 返回 0，输出 `syntax is ok` 与 `test is successful`；不检查端口是否被占用，也不发起上游连接 | 结合 `nginx -T` 查看合并后的最终配置，确认占位符已全部替换、`listen`/`map`/`proxy_pass $backend` 未变化；再用 `ss -lntp` 核对端口 |
| `<ALLOWED_SNI>` 命中 C2 | ClientHello 的 SNI 精确等于 `<ALLOWED_SNI>`，转发到 `<C2_UPSTREAM>`；TLS 由客户端与 C2 后端端到端握手，客户端需信任后端测试证书且证书 SAN 覆盖 `<ALLOWED_SNI>`；会话日志 `sni_class=allowed`、`upstream=<C2_UPSTREAM>`、`status=200`、`rc=0` | 用 `openssl s_client -connect 127.0.0.1:<LISTEN_PORT> -servername <ALLOWED_SNI> -showcerts` 查看实际出示证书；若握手失败先核对后端证书与客户端信任链 |
| `<DECOY_SNI>` 命中诱饵 | SNI 精确等于 `<DECOY_SNI>`，转发到 `<DECOY_UPSTREAM>`；日志 `sni_class=decoy`、`upstream=<DECOY_UPSTREAM>`；诱饵后端返回与真实站点无关的静态内容 | 核对诱饵站证书 SAN 与 `<DECOY_SNI>` 是否匹配；不要把诱饵上游配回本监听端口，避免环路 |
| 未知 SNI / 空 SNI / 非 TLS | 均命中 `default` 转发到 `<DECOY_UPSTREAM>`；未知 SNI 日志 `sni_class=unknown`，未发 SNI 或非 TLS 日志 `sni_class=empty`、`sni="-"`、`protocol="-"`；C2 后端不会收到这些连接 | 用 `curl --resolve scan.lab.test:<LISTEN_PORT>:127.0.0.1 https://scan.lab.test/` 或 `openssl s_client -noservername` 复现；核对日志 `upstream` 是否指向诱饵 |
| 客户端连接后不发 ClientHello | `preread_timeout 5s` 到期后 nginx 断开，会话日志 `status=400`、`rc=1`、`sni_class=empty`、`bytes_sent=0`、`session_time` 约 5 秒；无上游连接 | 这是慢速扫描/端口探活的常见表现；连续出现按检测规则聚合，正常客户端不会静默 5s 不发握手 |
| 上游拒绝连接或无法路由 | `<ALLOWED_SNI>` 会话转发失败，日志 `status=502`、`rc=2`，`error_log` 记 `connect() failed (111: Connection refused)` 等；不会自动改投诱饵上游 | 检查 `<C2_UPSTREAM>`/`<DECOY_UPSTREAM>` 对应测试服务是否监听、地址与端口是否正确、防火墙与路由是否放行 |
| 上游不响应或建连超时 | `proxy_connect_timeout 3s` 到期后会话失败，日志 `status=502/504`、`rc=2`，`error_log` 记 `upstream timed out`；已建立会话则由 `proxy_timeout 10m` 限制最长存活 | 用 `ss -lntp` 与后端测试服务日志确认上游是否存活；不要为排障把 `proxy_timeout` 无限加大，按长轮询上限设置 |
| 证书链或 SAN 与 SNI 不一致 | 重定向器不终结 TLS，无法在本机校验或修复；客户端按 `<ALLOWED_SNI>` 校验后端证书失败（常见 `certificate subject name does not match` / `SSL_ERROR_BAD_CERT_DOMAIN`），重定向器日志仍只显示 `upstream` 会话记录 | 用 `openssl s_client -servername <ALLOWED_SNI>` 或客户端 `curl` 错误确认后端证书；确认 C2 后端证书 SAN 覆盖 `<ALLOWED_SNI>`、诱饵后端证书覆盖 `<DECOY_SNI>`，不要把错误归因于 nginx |
| 非 root 绑定 `<LISTEN_PORT>=443` | `nginx -t` 可能通过，但启动/reload 时 `error_log` 报 `bind() to 0.0.0.0:443 failed (13: Permission denied)`；按 D02 归类为权限类（4） | 以 root 或具备 `CAP_NET_BIND_SERVICE` 的账户启动；或把 `<LISTEN_PORT>` 改为 ≥1024 的靶场端口并同步客户端端口与防火墙 |
| 端口被同机服务或 http 443 占用 | 启动/reload 报 `bind() to 0.0.0.0:443 failed (98: Address already in use)`；`stream` 与 `http` 同端口互斥，旧 worker 可能继续服务 | `ss -lntp` 找出占用进程；停掉冲突的 `http`/`https` 测试服务或改用其他端口；reload 前先做快照与备份 |
| 缺 `ssl_preread` 模块或占位符未替换 | `nginx -t` 返回 1，报 `unknown directive "ssl_preread"`（模块未编入）或数值/参数非法（占位符未替换）；按参数/配置错误归类（1） | 用 `nginx -V` 确认 `--with-stream_ssl_preread_module`；用 `grep -nE '<[A-Z0-9_]+>'` 检查渲染文件；换用含模块的官方发行包或重新构建 |
| `map` 值写主机名但缺 `resolver` | 启动可能通过；首个命中会话运行期解析失败，`error_log` 报 `no resolver defined to resolve ...`，会话记录非 200 状态，`rc` 按 `default 2` 归类 | 恢复用 `upstream` 组名 + IP 字面量，或保证第 2 段 `resolver <DNS_SERVER>` 指向可用靶场 DNS；用 `nginx -T` 核对最终 map 值 |
| 日志文件不可写 | worker 无法打开或写入 `<LOG_FILE>`，`error_log` 报权限/目录错误；访问日志缺失，影响分流观测 | 确认 `access_log` 目录存在且对 worker 账户可写、SELinux/AppArmor 未拦截；日志文件权限仅限实验用户，测试后删除 |
| 误用 `envsubst` 渲染整份配置 | `$ssl_preread_server_name`、`$backend`、`$upstream_addr`、`$status` 等被替换为空，`nginx -t` 报参数或语法错误，或 map/log 变量失效 | 删除渲染产物，改用 `sed` 只替换 `<...>` 占位符；渲染后用 `grep -n '\$'` 与 `nginx -T` 确认 nginx 变量仍在 |
| 客户端使用 ECH/加密 SNI | ClientHello 中无明文 SNI，`$ssl_preread_server_name` 为空，连接按 `default` 落诱饵上游；日志 `sni_class=empty` | 靶场客户端关闭 ECH；检测侧把“预期允许 SNI 却落诱饵且无明文 SNI”的会话单独归类，不误报为配置故障 |

## 对应检测观测

以下观测点按 nginx 官方 stream 模块文档、库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.3、2.5、3.4 节与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 整理；本卡为文档核对，未启动 nginx、未在隔离靶场采集日志或抓包，规则名、字段阈值与告警等级**写卡时回填**，不编造未入库规则。

- **stream access log 的分流落点**：日志 JSONL 每行记录 `sni`（`$ssl_preread_server_name`）、`sni_class`（`allowed`/`decoy`/`unknown`/`empty`）、`protocol`、`alpn`、`upstream`（`$upstream_addr`）、`status`、`bytes_sent`、`session_time`。判据是：`sni == <ALLOWED_SNI>` 的会话 `upstream` 必须指向 `<C2_UPSTREAM>`；`sni == <DECOY_SNI>` 与所有 `unknown`/`empty` 的会话 `upstream` 必须指向 `<DECOY_UPSTREAM>`。若出现 `sni_class=allowed` 却落诱饵，或 `sni_class=decoy`/`unknown` 却落 C2，说明 `map` 被改表、占位符渲染错误或上游组名冲突，属于配置漂移而非正常转发。库内检测映射 §2.5「域前置与重定向」的入口分流判据可迁移到此日志字段；具体规则名与阈值**写卡时回填**。
- **周期信标与长会话模式**：允许 SNI 的 C2 客户端通常按固定或抖动间隔重连，单会话可能因长轮询持续较长时间（`proxy_timeout 10m` 内）；日志中可看到同一 `sni=<ALLOWED_SNI>`、`upstream=<C2_UPSTREAM>` 上的周期性 `session_time` 分布与相对稳定的 `bytes_sent` 区间。将 `session_time` 从秒换算为 `duration_ms` 后按源地址与 SNI 聚合，可区分“周期轮询”与“一次性扫描”；误报来自正常浏览器/健康检查对 `<DECOY_SNI>` 的访问与共享 NAT 出口，阈值**写卡时回填**。
- **短连接扫描与 SNI 枚举**：扫描器或主动探测表现为同一源地址短时间对多个不同 `sni` 值发起连接，大量会话落 `default` 诱饵上游，常见 `session_time` 很小（亚秒级）、`bytes_sent` 很小、`status=400`（连上不发 ClientHello）或 `502/504`（上游未连通）；若探测者用已知 `<DECOY_SNI>` 或随机域名反复试探，`sni_class` 分布在 `unknown`/`decoy` 上而 C2 上游无对应流量。与 `error_log` 的 `preread` 超时、连接失败记录按时间关联；正常互联网扫描、健康检查、CT/资产测绘也会产生类似噪声，须结合资产白名单与频率阈值降噪，规则名与阈值**写卡时回填**。
- **证书链与 SNI 一致性**：由于本卡是 TLS 透传，nginx 访问日志看不到叶证书、证书链与 SAN；一致性要在客户端错误、上游测试服务日志或旁路 Zeek `ssl.log`/`x509.log` 中观察。客户端侧可用 `openssl s_client -connect <LISTEN_PORT> -servername <ALLOWED_SNI> -showcerts` 或 `curl` 错误码定位证书名不匹配；旁路侧按 [Zeek HTTP 请求响应字段](../../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md) 与 [用 Zeek uid 回查同一连接的 DNS 事务](../../../../网络流量/DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md) 的口径，将 `ssl.log` 的 `server_name` 与 `x509.log` 的 `subject`/`cert_chain_fuids` 关联，检查是否出现“SNI 为允许名但证书主体/链属于诱饵或无关域”“证书自签/链不完整”等组合。诱饵后端为 `<DECOY_SNI>` 准备自签测试证书在靶场属预期，不能仅凭“证书不受信”定性；检测映射 §2.5 的“TLS 证书与 SNI 不符”条目可迁移，规则名与阈值**写卡时回填**。
- **JA3/JA4、ALPN 与协议版本**：透传不修改客户端与后端之间的 TLS 握手，因此客户端原始 JA3/JA4 指纹由旁路传感器或 Zeek 从 ClientHello 计算；nginx 侧只记录预读得到的 `protocol`（如 `TLSv1.3`）与 `alpn`（如 `h2`、`http/1.1`），可作为轻量辅助字段与旁路指纹按五元组/时间对齐。若 `protocol`/`alpn` 为 `"-"` 且 `sni_class=empty`，更可能是非 TLS 探测或预读超时；注意 ECH/加密 SNI 会让 `sni` 为空但仍可能完成 TLS 握手，观测上要单独处理。库内检测映射 §2.3「TLS 指纹」与 §3.4 Zeek 字段落地给出关联字段口径；规则名、JA3/JA4 黑名单与阈值**写卡时回填**。
- **`error_log` 事件**：`/tmp/nginx-test/logs/sni_redirector_error.log`（相对 `-p /tmp/nginx-test/` 前缀，级别 `warn`）记录 `bind() ... failed (13: Permission denied)`、`bind() ... failed (98: Address already in use)`、`connect() failed`、`upstream timed out`、`no resolver defined to resolve`、`preread` 超时与配置重载错误。配置绑定错误说明重定向器未上线；上游错误与访问日志同时间的 `status=502/504` 对应；`no resolver defined` 表示 map/hostname 写法与 resolver 不一致。日志中不含私钥与 TLS 明文，排查时按时间戳与 `sni`/源地址关联即可。
- **旁路连接与流量侧**：在隔离靶场可在镜像口或上游测试主机抓包，核对每个 TCP 连接的目标端口、TLS ClientHello 的 SNI/ALPN、ServerHello 证书与后续加密记录；短连接扫描表现为大量 SYN→ClientHello→RST/FIN 或超时，允许 SNI 的信标表现为到 `<LISTEN_PORT>` 的稳定重连与较长加密记录流。注意重定向器只做 TCP 中继，Wireshark/Zeek 看到的仍是客户端与后端的端到端 TLS，不在中间生成新证书或新 JA3。
- **ATT&CK 回填**：`T1090.004`（Proxy: Domain Fronting，<https://attack.mitre.org/techniques/T1090.004/>）对应清单行指定的入口代理/SNI 分流与伪装形态，关联 `T1573.002`（Encrypted Channel: Asymmetric Cryptography，<https://attack.mitre.org/techniques/T1573.002/>）对应透传 TLS 的非对称握手与端到端加密；库内衔接为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.3、§2.5、§3.4）与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。本卡专属规则条目、规则名与阈值**写卡时回填**，不编造未入库规则。

### 检测信号与字段速查

下表把本卡可落地的检测信号、数据来源、正常基线与误报条件并列，供写规则与靶场训练对照；规则名、阈值与告警等级在正式入库时再按检测映射回填，本卡不虚构不存在的规则。

| 检测信号 | 主要字段 / 数据来源 | 正常基线示例 | 误报与降噪条件 |
| --- | --- | --- | --- |
| 允许 SNI 命中 C2 上游 | stream log：`sni_class=allowed` 且 `upstream=<C2_UPSTREAM>` | 固定 `<ALLOWED_SNI>` 的周期/长轮询会话 | 上游故障或配置漂移会出现 allowed→decoy，应作为配置事件而非恶意行为 |
| 未知 SNI 落诱饵 | stream log：`sni_class=unknown` 且 `upstream=<DECOY_UPSTREAM>` | 偶发探测、资产扫描 | 互联网扫描/健康检查常产生大量 unknown，需按源与频率聚合 |
| 无 SNI / 非 TLS 探测 | stream log：`sni_class=empty`、`status=400`、`session_time≈5` | 端口探活、误连明文客户端 | 正常业务客户端不应漏发 SNI；提前排查客户端配置可减少噪声 |
| 短连接风暴 | stream log：`session_time` 极小、`bytes_sent` 低、同源多样 `sni` | 单源低频重连 | 共享 NAT、扫描器、CDN 回源或负载均衡探活会集中出现；需白名单 |
| 上游失败集中 | stream log：`rc=2`、`status=502/504`；`error_log`：`connect() failed`/`upstream timed out` | 偶发单会话失败 | 后端维护、端口错误、超时阈值过短都会造成；先排除运维变更 |
| 证书链与 SNI 不一致 | 客户端错误、`openssl s_client`、Zeek `ssl.log`/`x509.log`、旁路抓包 | 允许 SNI 对应 C2 证书，诱饵 SNI 对应诱饵证书 | 靶场自签证书天然“不受公共信任”，不能只看信任状态；需看主体/SAN/链 |
| 客户端指纹异常 | 旁路 Zeek/传感器 JA3/JA4；stream log 的 `protocol`/`alpn` 仅作辅助 | 固定客户端库的稳定 JA3/JA4/ALPN | 浏览器与库版本升级会改变指纹；不能仅凭单个 JA3 判定 |
| 加密 SNI 导致落诱饵 | stream log：`sni="-"/sni_class=empty` 且期望名字未出现 | 靶场关闭 ECH 时不应出现 | 客户端启用 ECH 或代理改写握手会触发；需核对客户端配置 |
| 分流规则被改表 | stream log 交叉表出现 allowed→decoy 或 unknown→c2 | 只有四类固定组合 | 人为维护误操作、占位符漏渲染、上游组重名；以配置变更审计为主 |
| 日志权限或缺失异常 | 主机文件审计、`error_log` 权限错误、采集断流 | 日志持续追加、权限受控 | 磁盘满、轮转未 reopen、SELinux/AppArmor 拦截均会产生，属运维噪声 |

## 清理与回滚

- 变更前备份：在修改任何现有 nginx 之前，保存当前配置快照（`nginx -T > /tmp/nginx-backup.conf` 或备份配置目录）、监听端口（`ss -lntp`）、若改动防火墙则保存 `iptables-save`/nftables 规则，以及日志轮转配置；靶场虚拟机可先打快照。恢复时以备份为准，不要凭记忆重写。
- 停止与恢复 nginx：若为独立靶场实例（单独 `pid` 与 `-p` 前缀），用 `nginx -s quit -c /tmp/nginx.conf -p /tmp/nginx-test/` 或按该前缀的 pid 文件停止，再用 `ss -lntp | grep :<LISTEN_PORT>` 确认端口已释放；若临时装到系统 nginx，删除新增的 stream 配置片段或恢复备份文件，执行 `nginx -t` 通过后再 `nginx -s reload`（systemd 管理时用 `systemctl reload nginx`），确认 `error_log` 无新报错。
- 删除测试产物与证书：删除渲染生成的 `nginx.conf` 副本、临时前缀目录、`<LOG_FILE>` 与自检产生的 `/tmp` 文件；删除为本卡生成的测试证书、私钥与测试 CA 的靶场临时副本以及参数 JSON `sni-redirector.json`；删除前确认仓库中没有证书、私钥、渲染配置、JSONL 日志或 `nginx.conf` 副本残留，本卡目录只保留 Markdown。
- 恢复系统与网络设置：若为靶场修改过 `/etc/hosts`、`/etc/resolv.conf` 或 DNS 模拟服务，按备份恢复并刷新解析缓存；若修改过防火墙/转发或 `proxy` 相关设置，按备份恢复（`iptables-restore --test` 确认后再恢复）；停止自建的 C2 与诱饵测试 TLS 服务，确认无残留监听在 `<C2_UPSTREAM>`、`<DECOY_UPSTREAM>` 与 `<LISTEN_PORT>`。
- 清除环境变量与会话状态：Bash `unset CSKF_LISTEN_PORT CSKF_ALLOWED_SNI CSKF_C2_UPSTREAM CSKF_DECOY_SNI CSKF_DECOY_UPSTREAM CSKF_DNS_SERVER CSKF_LOG_FILE`，PowerShell `Remove-Item Env:CSKF_LISTEN_PORT,Env:CSKF_ALLOWED_SNI,Env:CSKF_C2_UPSTREAM,Env:CSKF_DECOY_SNI,Env:CSKF_DECOY_UPSTREAM,Env:CSKF_DNS_SERVER,Env:CSKF_LOG_FILE`；若临时启用了抓包或 Zeek，停止采集会话并删除含客户端地址的抓包副本或仅保留脱敏结果。
- 复验：`nginx -t`（若系统配置保留，应回到修改前状态）；`ss -lntp` 确认无本卡测试端口残留监听；`curl` 对原靶场地址不再得到本卡分流结果或恢复原先服务；`diff` 备份与当前配置无本卡残留；仓库 `git status` 仅包含本卡 Markdown 的预期改动，无二进制、日志与密钥。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽的配置注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符口径、配置注入、JSON Lines 字段、退出码 0–4 与依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-97 需求行与完成标准（写卡时只读核对，未改清单）。
- [控制通道与远程任务代码卡 README](../README.md)：本目录导航与代码卡约定。
- [重定向器过滤与转发（nginx/iptables）](../redirector/nginx与iptables规则.md)：同一 `stream` + `ssl_preread` 模板、`map`/`upstream`/`log_format` 写法与 iptables/nginx 取舍参照（未复制正文）。
- [Host 与 SNI 分离的域前置客户端](../transport/域前置Host与SNI分离.md)：客户端侧 SNI 与 HTTP Host 分离、证书 SAN 校验与 `T1090.004` 检测口径参照（未复制代码）。
- [自签测试CA与校验](../transport/自签测试CA与校验.md)：靶场测试 CA、后端证书 SAN 与客户端校验口径。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.3、§2.5、§3.4）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)：TLS 指纹、域前置/重定向观测点与审计停止条件（仅引用指标口径，未复制正文）。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| nginx：ngx_stream_ssl_preread_module | <https://nginx.org/en/docs/stream/ngx_stream_ssl_preread_module.html> | `ssl_preread on`、按 `$ssl_preread_server_name` 选择 upstream 的示例、`$ssl_preread_protocol`、`$ssl_preread_alpn_protocols`、需 `--with-stream_ssl_preread_module` 构建 |
| nginx：ngx_stream_map_module | <https://nginx.org/en/docs/stream/ngx_stream_map_module.html> | `map` 的 `default`、字符串不区分大小写、`hostnames;` 语义与 `volatile` |
| nginx：ngx_stream_proxy_module | <https://nginx.org/en/docs/stream/ngx_stream_proxy_module.html> | `proxy_pass` 带变量语义、`proxy_connect_timeout`、`proxy_timeout`、`proxy_buffer_size`、`proxy_socket_keepalive` |
| nginx：ngx_stream_upstream_module | <https://nginx.org/en/docs/stream/ngx_stream_upstream_module.html> | `upstream` 的 `server`、`max_fails`/`fail_timeout`、`backup`、`$upstream_addr`；无 HTTP 式连接复用 |
| nginx：ngx_stream_core_module | <https://nginx.org/en/docs/stream/ngx_stream_core_module.html> | `listen`、`resolver`、`resolver_timeout`、`preread_timeout`、`preread_buffer_size`、`tcp_nodelay` |
| nginx：ngx_stream_log_module | <https://nginx.org/en/docs/stream/ngx_stream_log_module.html> | stream `log_format`（含 `escape=json`）、`access_log`、`buffer`/`flush`、`$status`/`$bytes_sent`/`$session_time` |
| nginx：Command-line parameters、Download | <https://nginx.org/en/docs/switches.html>、<https://nginx.org/en/download.html> | `-t` 测试配置、`-T` 输出最终配置、`-s reload`/`reopen`；2026-12-23 页面 stable 1.30.9、mainline 1.31.11、legacy 1.26.3 |
| RFC 6066（Transport Layer Security (TLS) Extensions: Extension Definitions） | <https://www.rfc-editor.org/rfc/rfc6066.html> | TLS SNI 扩展（`server_name`）语义 |
| RFC 8446（The Transport Layer Security (TLS) Protocol Version 1.3） | <https://www.rfc-editor.org/rfc/rfc8446.html> | TLS 1.3 握手与加密 SNI/ECH 相关背景（仅作术语与协议阶段参照） |
| MITRE ATT&CK：T1090.004、T1573.002 | <https://attack.mitre.org/techniques/T1090.004/>、<https://attack.mitre.org/techniques/T1573.002/> | Proxy: Domain Fronting；Encrypted Channel: Asymmetric Cryptography |

### 许可与证据状态

本文与所附 nginx 配置模板为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-23。文中引用的 nginx、F5、OpenSSL、curl、jq、IETF RFC、MITRE ATT&CK 名称与文档归各自发布方所有，仅作出处标注，未复制其正文或代码；第三方组件的使用与分发遵守其原许可。示例中的 `c2.lab.test`、`decoy.lab.test`、`127.0.0.1`、`8443`、`9443`、`/tmp/nginx-test/logs/sni_redirector.jsonl`、时间戳与日志数值均为隔离靶场占位值或虚构示例，不含真实域名、公网地址、令牌、凭据、密钥与证书。

证据状态：`文档核对`（静态撰写并对照 nginx 官方文档、RFC 与库内检测映射；本机未安装运行 nginx、未生成测试证书、未启动后端测试服务，未在隔离靶场采集日志或抓包，故不写成 `靶场实测`）。
