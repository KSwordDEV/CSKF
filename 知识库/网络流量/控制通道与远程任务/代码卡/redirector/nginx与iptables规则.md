# 重定向器过滤与转发（nginx/iptables）
语言/运行时：nginx 配置（`nginx.conf` + 可选 `stream` 块）+ iptables 规则与 Bash 脚本 ｜ 平台与架构：Linux x86_64（IPv4；IPv6 说明见正文） ｜ 依赖与版本：nginx 1.24+（含 `ngx_http_map_module`、`ngx_http_proxy_module`、`ngx_http_ssl_module`、`ngx_http_limit_req_module`，可选 `ngx_stream_ssl_preread_module`；D02 新卡基线 1.26+，2026-12-22 官方 stable 1.30.9 / mainline 1.31.11）、`openssl` 3.x（生成自签证书）、iptables 1.8.x 或 nftables、`nginx -t`、`iptables-restore --test` ｜ 前提与权限：仅自有域名与已授权的隔离靶场，公网部署只允许自己的域名与主机；TLS 终止证书为自签或自有证书；root 配置 iptables、nginx reload 权限 ｜ 动作：按 UA/路径/SNI 过滤并将命中流量反代到 `<C2_HOST>`/`<C2_PORT>`，未命中回退诱饵站 `<DECOY_HOST>`，并用 nginx `limit_req` 与 iptables `-m recent` 限速保护 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<URI>`、`<MAX_FRAME>`、`<ALLOWED_UA>`、`<DOMAIN>`、`<DECOY_HOST>`、`<TLS_CERT>`、`<TLS_KEY>`、`<TLS_CA>` ｜ 证据状态：文档核对

## 用途、拓扑与边界

本卡把一台 Linux 主机配置成入口重定向器：客户端只连接自有域名 `<DOMAIN>` 的 443 端口，重定向器按 TLS SNI、HTTP `Host`、`User-Agent` 与 URI 前缀判断请求是否发往后端 C2；命中时把请求反向代理到 `<C2_HOST>:<C2_PORT>`，未命中时回退到诱饵站 `<DECOY_HOST>`，并对单源 IP 的连接/请求速率设上限。后端遵循 [协议与帧格式约定](../协议与帧格式约定.md)（D03）与 [server/API契约](../server/API契约.md)（D04）：HTTPS 下的 `<URI>/register`、`<URI>/poll`、`<URI>/result`、`<URI>/healthz` 使用 D04 的状态码与错误短码；重定向器不解析业务信封，只转发 HTTP 请求与响应。

拓扑：`客户端 → nginx/iptables 重定向器（443；80 只做跳转）→ 命中时后端 C2 <C2_HOST>:<C2_PORT>，未命中时诱饵站 <DECOY_HOST>`。卡内给出两种互斥的 443 入口实现：nginx 在 443 上终止 TLS，能检查 UA、Host、URI 并注入 `X-Forwarded-*`；iptables 在 `nat` 表 `PREROUTING` 做四层 `DNAT`，只按源网段、目标端口与连接频率限速后转发，不检查 HTTP 内容。同一地址端口不能同时由 nginx 监听和由 DNAT 改写；不要在同一台机器的 443 上同时启用两种入口。

边界：仅用于自有域名、自有主机和已获授权的隔离靶场；不针对第三方站点、第三方域名或他人主机。TLS 终止意味着重定向器能看到请求方法、URI、请求头与请求体的明文，必须自行管理 `<TLS_CERT>`/`<TLS_KEY>` 的权限、备份与销毁；访问日志可能含客户端 IP、URI 与 UA，只在受控环境保留并按需脱敏。本卡不提供规避执法、隐藏对第三方攻击来源或搭建滥用基础设施的方法；公网部署只允许自己的域名与主机，并遵守所在地法律与服务条款。

相关卡与文档：多后端健康探测与故障切换配置见 [健康检查与失败切换脚本.md](健康检查与失败切换脚本.md)；上线、预热、扩容切换与退役状态机见 [重定向器生命周期与域名证书分类.md](重定向器生命周期与域名证书分类.md)。

## 占位符与配置注入

D02 已有占位符沿用其类型与默认值；`<ALLOWED_UA>` 与 `<DECOY_HOST>` 为本卡补充，按 D02 同一命名规则在卡内声明，D02/D18 表登记由维护者合并。默认值仅用于回环或隔离靶场，不是可部署配置。

| 占位符 | 类型与默认值 | 用途与约束 |
| --- | --- | --- |
| `<C2_HOST>` | host，默认 `127.0.0.1`（D02） | 后端 C2 的地址；nginx `upstream`/`proxy_ssl_name`/iptables `DNAT --to-destination` 共用。靶场用回环或私网地址，公网只填自有主机 |
| `<C2_PORT>` | uint16，默认 `8443`（D02） | 后端 C2 的 HTTPS 端口；D04 不提供明文 HTTP，nginx 上游用 `https://` |
| `<URI>` | string，默认 `/api/v1`（D02） | 受保护路径前缀；配置用 `location ^~ <URI>/` 匹配，其他路径一律回退诱饵 |
| `<MAX_FRAME>` | uint32，默认 `1048576`（D02） | 请求体上限，与 D04 生效的 `max_frame` 取同一值；写入 `client_max_body_size` |
| `<DOMAIN>` | host，默认 `lab.test`（D02） | 客户端访问的自有域名；证书 SAN、SNI、`Host` 校验都要求等于该值，测试用 `.test` 保留名 |
| `<ALLOWED_UA>` | string，默认 `cskf-lab-agent/1.0`（本卡补充） | 允许的 `User-Agent` PCRE 片段，写入 `map $http_user_agent` 的 `~*` 正则；应选不含正则元字符的固定 token，含有 `.`、`/` 等字符时按 PCRE 规则转义或接受其通配含义 |
| `<DECOY_HOST>` | host，默认 `decoy.lab.test`（本卡补充） | 未命中时 302 跳转的诱饵站域名；必须是独立诱饵站，不能又指向本重定向器自身，否则产生重定向循环 |
| `<TLS_CERT>` | path，默认 `./certs/server.crt`（D02） | 重定向器对外提供的 `<DOMAIN>` 证书（自签或自有 CA 签发），PEM，不提交 |
| `<TLS_KEY>` | path，默认 `./certs/server.key`（D02） | `<TLS_CERT>` 对应私钥，权限 `0600`，不入日志、不提交 |
| `<TLS_CA>` | path，默认 `./certs/ca.crt`（D02） | nginx 校验后端 `<C2_HOST>:<C2_PORT>` 证书的信任锚（D04 实验 CA）；后端用公共 CA 时改为系统 CA 包 |

nginx 配置是模板：部署前替换 `<...>` 占位符；不要把 `envsubst` 直接套在 nginx 配置上，它会一并替换 `$host`、`$uri`、`$ssl_server_name` 等 nginx 变量，导致配置语义改变。iptables 脚本读取 `CSKF_C2_HOST`/`CSKF_C2_PORT`（D02 环境变量名），未设置时回退到脚本内的 D02 靶场默认 `127.0.0.1`/`8443`（注释标明对应占位符）；另用 `WAN_IF`、`ALLOWED_NET`、`LAN_IF`、`ENABLE_FORWARD`、`BACKUP_DIR`、`RECENT_NAME`、`LISTEN_PORT` 控制网卡、白名单网段与备份位置。`<ALLOWED_UA>` 与 `<DECOY_HOST>` 只出现在配置模板和自检命令中，不写入任何凭据或真实主机信息。

## 机制与取舍

**nginx 开源版与商业版差异**：本卡只使用开源版自带的模块。`ngx_http_map_module`、`ngx_http_proxy_module` 的被动失败检测（`max_fails`/`fail_timeout`、`proxy_next_upstream`）、`ngx_http_limit_req_module` 的基础漏桶限流、`ngx_stream_ssl_preread_module` 的 SNI 预读和 TLS 终止均为开源功能。NGINX Plus/Enterprise 增加主动健康检查、上游组动态重配置 API、集群级限流状态同步等商业能力；官方模块文档还标明 `proxy_next_upstream` 的 `denied` 参数（1.29.3 起）与 `limit_req_zone` 的变量 `rate`（1.31.3 起）属商业订阅。本卡不使用这些商业指令，迁移到商业版时也不需要改动配置结构。

**`if` 在 `location` 中的限制**：`if` 属于 `ngx_http_rewrite_module`（`ngx_http_core_module` 手册只在部分指令的上下文里引用 `if in location`，并不列出 `if`/`return` 的语法），在 `server`/`location` 上下文生效，条件成立时请求会被分配一套由 `if` 块派生的嵌套配置。nginx 官方 Wiki 说明：在 `location` 的 `if` 中只有 `return ...;` 与 `rewrite ... last;` 是可靠用法；把 `proxy_pass`、`try_files`、`add_header` 等写进 `if` 可能得到非预期行为，甚至触发段错误，例如 `location` 内存在 `if` 时带 URI 的 `proxy_pass` 可能不按预期改写 URI、`try_files` 可能失效。因此本卡用 `map` 把 SNI、Host、UA 三个条件合成一个变量 `$pass_c2`，在 `location` 内只用 `if ($pass_c2 = 0) { return 302 ...; }` 做回退；路径过滤交给 `location ^~ <URI>/`，不使用 `if` 包裹 `proxy_pass`。需要按变量选择上游时，优先用 `map` 生成目标名并单独验证 `proxy_pass` 带变量时的 URI 与 `resolver` 行为，而不是在 `if` 里分支。

**`proxy_pass`、`proxy_set_header` 与 `proxy_next_upstream`**：`proxy_pass https://c2_backend;` 不带 URI 部分，nginx 会把客户端原始请求 URI（含查询串）原样转给上游；带 URI 时会用该 URI 替换匹配的 location 前缀，正则 location、命名 location 或 `proxy_pass` 使用变量时有额外限制。`proxy_set_header` 在 `http`/`server`/`location` 生效，且当前层级只要出现一条该指令就不再继承上层全部 `proxy_set_header`，所以本卡在 `location` 内把 `Host`、`X-Real-IP`、`X-Forwarded-For`、`X-Forwarded-Proto`、`X-Forwarded-Host`、`Connection` 一次写全；`$proxy_add_x_forwarded_for` 在客户端传入的 `X-Forwarded-For` 后追加 `$remote_addr`，客户端可以伪造左侧内容，后端只能信任重定向器追加的最右一跳。`proxy_next_upstream` 默认只对 `error timeout` 换下一台服务器，本卡显式加入 `http_502 http_503 http_504`；官方文档说明：只有在尚未向客户端发送任何响应时才能换服务器，`error`/`timeout`/`invalid_header` 总是计为失败尝试，`http_5xx` 仅当写进该指令时才计入 `max_fails`，`POST` 等非幂等方法在请求体已发出后默认不重试（需显式 `non_idempotent` 才重试，可能造成 `/result` 重复提交，本卡不开启），`proxy_next_upstream_tries` 与 `proxy_next_upstream_timeout` 限制重试次数和总时间。换服务器发生在 `upstream` 组内；只有一个 `server` 时没有“下一台”可换，失败直接以 502/504 返回客户端，配置第二台后端或 `backup` 后才真正发生切换。

**TLS 终止与 `stream` + `ssl_preread` 的取舍**：本卡的 nginx HTTP 模式在 443 终止 TLS，能读取 `$http_user_agent`、`$host`、`$uri` 并按路径过滤，能改写到后端的 `Host` 与 `X-Forwarded-*`，能用 `client_max_body_size` 与 `limit_req` 在七层限流；代价是重定向器持有 `<TLS_KEY>` 并接触明文，需要在 `location` 内用 `https://` 再连后端，并通过 `proxy_ssl_verify on`、`proxy_ssl_trusted_certificate <TLS_CA>`、`proxy_ssl_name <C2_HOST>` 校验后端证书。纯四层方案由 `stream` 模块的 `ssl_preread on` 在握手阶段读取 ClientHello，不终止 TLS：用 `map $ssl_preread_server_name $sni_upstream { <DOMAIN> c2_tls; default decoy_tls; }` 把 SNI 映射到 upstream 组，再由 `proxy_pass $sni_upstream;` 转发；优点是端到端 TLS 保持、重定向器不持有私钥、不看到明文，客户端仍可校验后端证书或指纹；缺点是完全看不到 UA、Host、URI，不能做七层过滤与 `X-Forwarded-*`，而且后端证书必须覆盖客户端校验的名字（客户端访问 `<DOMAIN>` 时，透传的 SNI 也是 `<DOMAIN>`，后端只持有 `<C2_HOST>` 证书就会校验失败）。`ngx_stream_ssl_preread_module` 官方文档注明需以 `--with-stream_ssl_preread_module` 构建（发行版包通常已编入，用 `nginx -V` 核对）；`stream` 与 `http` 不能在同一 `address:port` 上同时监听 443，二选一或改用不同地址/端口。

**iptables `PREROUTING DNAT` 与 `-m recent`**：`DNAT` 只在 `nat` 表的 `PREROUTING`、`OUTPUT` 及仅被它们调用的自定义链中合法；命中后改写目的地址/端口，并借助 conntrack 让该连接后续包沿用同一映射，目标本身是终止动作，不再检查后续规则。`-m recent` 按源地址维护动态列表：`--set` 添加或刷新条目，`--rcheck` 只检查，`--update` 检查并刷新时间戳；`--seconds N`、`--hitcount K` 必须和 `--rcheck` 或 `--update` 同用，表示“N 秒内命中次数达到 K”，`--hitcount` 不得超过内核模块 `ip_pkt_list_tot`（默认 20），超过会被拒绝；列表默认最多记录 `ip_list_tot=100` 个地址，位于 `/proc/net/xt_recent/<name>`，可读、可写入 `+addr`/`-addr`/`/` 清空。`DNAT` 目标本身没有源地址限制，源网段、入接口、目的端口都靠同一规则上的匹配项实现。本卡把 DROP 规则放在前、`--set` 与 `DNAT` 规则放在后，并用 `-m conntrack --ctstate NEW` 让 recent 统计新建连接而不是每个数据包。nftables 的等价写法是在 `table ip nat` 中定义 `chain prerouting { type nat hook prerouting priority dstnat; ... }`，用 `dnat to <C2_HOST>:<C2_PORT>` 改写目的地址（IPv6 写 `[addr]:port`），按源限速则用带 `timeout`/`dynamic` 标志的集合，或 `limit` 语句/对象；选 iptables 是因为需求与脚本基线固定、`-m recent` 规则短且可通过 `/proc/net/xt_recent` 直接观察。现代发行版的 `iptables` 可能是 nftables 兼容后端（`iptables -V` 可看），`iptables-save`/`iptables-restore` 用法不变。本卡只配置 IPv4；需要 IPv6 时另写 `ip6tables` 或 `inet` 表 nftables 规则，并把 `-s` 网段换成 IPv6 前缀。

## 代码单元

以下命令用 OpenSSL 3.x 生成仅用于隔离靶场的自签证书，并打印 SAN 供核对；生产或需要后端链校验时按 D04 第 9.5 节用实验 CA 签发。
```bash
openssl req -x509 -newkey rsa:2048 -sha256 -days 90 -noenc \
  -keyout "<TLS_KEY>" -out "<TLS_CERT>" \
  -subj "/CN=<DOMAIN>" \
  -addext "subjectAltName=DNS:<DOMAIN>" \
  -addext "basicConstraints=critical,CA:FALSE" \
  -addext "keyUsage=critical,digitalSignature,keyEncipherment" \
  -addext "extendedKeyUsage=serverAuth"
chmod 600 "<TLS_KEY>"
openssl x509 -in "<TLS_CERT>" -noout -subject -ext subjectAltName
```
条件：仅用于隔离靶场或自有域名；自签证书只作测试，使用后删除；不得把 `<TLS_KEY>`、真实域名证书或 CA 私钥提交入库；本机 OpenSSL 3.5.7 在临时目录用 1 天有效期核对了同结构命令的语法与 SAN 输出，临时文件已删除。
检测/噪声：纯本机文件生成，不产生网络流量；证书透明日志不记录自签证书；主机文件审计会看到 `openssl` 进程与私钥文件创建，私钥权限为 `0600`；证书 SAN 只含占位域名。
以下为可独立使用的 nginx 主配置模板（保存为 `nginx.conf.in`，替换占位符后放到 nginx 配置目录），包含 `map $http_user_agent`、SNI/Host 合成判断、`if` 回退、`location` 前缀匹配、到 `<C2_HOST>:<C2_PORT>` 的 HTTPS 反代、`proxy_next_upstream`、`client_max_body_size`、TLS 终止与 JSON 访问日志。
```nginx
worker_processes auto;
pid /run/nginx.pid;
error_log /var/log/nginx/redirector_error.log info;

events {
    worker_connections 1024;
}

http {
    server_tokens off;

    # 只记录排障需要的字段；上线前按日志保留要求限制文件权限与轮转，原始 UA 仅在受控靶场保留。
    log_format redirector escape=json
        '{"ts":"$time_iso8601","src":"$remote_addr","sni":"$ssl_server_name","host":"$host",'
        '"method":"$request_method","uri":"$uri","ua":"$http_user_agent","status":$status,'
        '"upstream":"$upstream_addr","upstream_status":"$upstream_status",'
        '"bytes":$body_bytes_sent,"rt":$request_time,"xff":"$http_x_forwarded_for"}';
    access_log /var/log/nginx/redirector_access.log redirector buffer=32k flush=5s;
    open_log_file_cache max=1000 inactive=30s valid=1m;

    # 与 D04 的 max_frame 取同一值；超过时由 nginx 直接回 413，不再请求后端。
    client_max_body_size <MAX_FRAME>;
    client_body_timeout 15s;
    client_header_timeout 10s;
    keepalive_timeout 30s;

    # UA 用不区分大小写的 PCRE 片段匹配；<ALLOWED_UA> 需按 PCRE 规则书写。
    map $http_user_agent $ua_allowed {
        default         0;
        "~*<ALLOWED_UA>" 1;
    }

    # TLS 终止时 $ssl_server_name 是客户端 SNI；未发 SNI 时为空，按不匹配处理。
    map $ssl_server_name $sni_allowed {
        default       0;
        "<DOMAIN>"    1;
    }

    # $host 取自请求行/Host 头/匹配的 server_name，已去掉端口并转小写。
    map $host $host_allowed {
        default       0;
        "<DOMAIN>"    1;
    }

    # 三个条件必须同时为 1；字符串 map 不区分大小写。
    map "$sni_allowed:$host_allowed:$ua_allowed" $pass_c2 {
        default 0;
        "1:1:1" 1;
    }

    # 按客户端 IP 的漏桶限流；速率与突发值按靶场客户端数量调整。
    limit_req_zone $binary_remote_addr zone=perip:10m rate=5r/s;

    # 单节点上游；如需实际故障切换，再在组内增加第二个 C2 节点或 backup 条目。
    upstream c2_backend {
        server <C2_HOST>:<C2_PORT> max_fails=3 fail_timeout=30s;
        keepalive 16;
    }

    # 80 端口：未知 Host 一律回诱饵，自有域名跳转到 HTTPS。
    server {
        listen 80 default_server;
        server_name _;
        return 302 https://<DECOY_HOST>/;
    }

    server {
        listen 80;
        server_name <DOMAIN>;
        return 301 https://<DOMAIN>$request_uri;
    }

    # 443 上唯一的虚拟主机，因此同时是默认服务器；未知 SNI 也会落到这里再按 map 回退。
    server {
        listen 443 ssl default_server;
        server_name <DOMAIN>;
        ssl_certificate <TLS_CERT>;
        ssl_certificate_key <TLS_KEY>;
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_session_cache shared:RedirectorTLS:10m;
        ssl_session_timeout 10m;

        # 服务级限流覆盖命中与回退请求；如希望诱饵始终返回 302，可把这两行移到下面的 location。
        limit_req zone=perip burst=10 nodelay;
        limit_req_status 429;

        # ^~ 使该前缀优先于正则 location；末尾 / 避免 /api/v1x 被误当作 /api/v1。
        location ^~ <URI>/ {
            # 官方 Wiki：location 内的 if 只安全使用 return / rewrite ... last。
            if ($pass_c2 = 0) {
                return 302 https://<DECOY_HOST>/;
            }

            # 不带 URI 的反向代理会原样透传原始请求 URI 与查询串。
            proxy_pass https://c2_backend;
            proxy_http_version 1.1;
            proxy_set_header Host <DOMAIN>;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_set_header X-Forwarded-Host $host;
            proxy_set_header Connection "";

            # 到后端的 TLS：校验证书链与 <C2_HOST> 名称，不关闭校验。
            proxy_ssl_server_name on;
            proxy_ssl_name <C2_HOST>;
            proxy_ssl_verify on;
            proxy_ssl_trusted_certificate <TLS_CA>;

            proxy_connect_timeout 3s;
            proxy_send_timeout 10s;
            proxy_read_timeout 40s; # 大于 D04 长轮询上限 30 秒
            proxy_next_upstream error timeout http_502 http_503 http_504;
            proxy_next_upstream_tries 2;
            proxy_next_upstream_timeout 10s;
        }

        # 不在 <URI>/ 前缀下的路径全部回退诱饵站。
        location / {
            return 302 https://<DECOY_HOST>/;
        }
    }
}
```
条件：仅用于自有域名与授权隔离靶场；替换全部 `<...>` 后以 `nginx -t` 校验再 reload；上游按 D04 提供 HTTPS，`<TLS_CA>` 能验证 `<C2_HOST>:<C2_PORT>` 证书的 SAN；`<DECOY_HOST>` 指向独立诱饵站，不能指回本机同一 server。
检测/噪声：访问日志出现 `sni`/`host` 不一致的记录、302 回退比例升高、`status` 429 或 `upstream_status` 5xx 时说明过滤或限流被触发；`error_log` 记录 `limiting requests`、`upstream timed out`、`SSL_do_handshake() failed` 等事件；正常 C2 轮询表现为 `/api/v1/poll` 周期请求与偶发 `/result`。
以下为可选的 `stream` 配置：当选择四层 TLS 透传而不是终止 TLS 时，用 `ssl_preread on` 按 SNI 把 `<DOMAIN>` 分到后端 C2，其他 SNI 分到诱饵站；它必须放在主配置的 `stream {}` 块且不能与上面的 `http` 443 监听共存。
```nginx
stream {
    map $ssl_preread_server_name $sni_upstream {
        default     decoy_tls;
        "<DOMAIN>"  c2_tls;
    }

    upstream c2_tls {
        server <C2_HOST>:<C2_PORT>;
    }

    upstream decoy_tls {
        server <DECOY_HOST>:443;
    }

    log_format stream_redirector escape=json
        '{"ts":"$time_local","src":"$remote_addr","sni":"$ssl_preread_server_name",'
        '"upstream":"$upstream_addr","status":$status,"bytes_sent":$bytes_sent,"session_time":"$session_time"}';
    access_log /var/log/nginx/redirector_stream.log stream_redirector buffer=32k flush=5s;

    server {
        listen 443;
        ssl_preread on;
        proxy_pass $sni_upstream;
        proxy_connect_timeout 3s;
        proxy_timeout 60s;
    }
}
```
条件：nginx 构建包含 `--with-stream` 与 `--with-stream_ssl_preread_module`，并用 `nginx -V` 核对；启用时停用或改端口避开 `http` 的 443 监听；客户端校验 `<DOMAIN>` 时后端证书必须覆盖 `<DOMAIN>`，否则客户端会报证书名不匹配。
检测/噪声：stream 日志记录 SNI、上游地址、状态与字节数，但看不到 HTTP 路径与 UA；未知 SNI 的连接全部落到诱饵站，扫描 SNI 时会出现大量短连接；透传链路中 TLS 握手指纹与证书由后端决定，重定向器侧不作为 TLS 终止点。
以下为 iptables 设置/清理脚本（保存为 `redirector-iptables.sh`），用 `PREROUTING` 的 `DNAT --to-destination <C2_HOST>:<C2_PORT>` 把 443 转发到后端，用 `-m recent` 做每源新建连接限速，并提供 `iptables-save` 备份、`iptables-restore --test` 校验与恢复。
```bash
#!/usr/bin/env bash
# 用途：在隔离靶场的 Linux 重定向器上设置/检查/清理 443 到 <C2_HOST>:<C2_PORT> 的 DNAT 与 recent 限速。
# 输入：子命令 apply|render|check|delete|restore <FILE>；CSKF_C2_HOST/CSKF_C2_PORT 或占位符；WAN_IF、ALLOWED_NET 等环境变量。
# 权限：apply/delete/restore/check 需 root；只在自有域名与已授权隔离靶场使用，勿在共享主机上直接恢复整表备份。
set -euo pipefail

# 默认值仅用于单机回环靶场，分别对应占位符 <C2_HOST> 与 <C2_PORT>；部署时用环境变量或改这两行
C2_HOST="${CSKF_C2_HOST:-127.0.0.1}"
C2_PORT="${CSKF_C2_PORT:-8443}"
WAN_IF="${WAN_IF:-eth0}"                        # 客户端流量进入重定向器的网卡
ALLOWED_NET="${ALLOWED_NET:-192.168.56.0/24}"   # 仅允许隔离靶场客户端网段，部署时改为自有白名单
LAN_IF="${LAN_IF:-eth1}"                        # 仅 ENABLE_FORWARD=1 跨主机转发时使用
ENABLE_FORWARD="${ENABLE_FORWARD:-0}"           # C2 在本机用 0；C2 在另一台主机用 1
BACKUP_DIR="${BACKUP_DIR:-/var/backups/cskf-redirector}"
RECENT_NAME="${RECENT_NAME:-c2x443}"
LISTEN_PORT="${LISTEN_PORT:-443}"

# 公共匹配：指定入接口、源网段、TCP 443，且只匹配新建连接（recent 统计连接次数而不是每个数据包）
MATCH=(-i "$WAN_IF" -s "$ALLOWED_NET" -p tcp --dport "$LISTEN_PORT" -m conntrack --ctstate NEW)
# 超阈值丢弃：--rcheck 只检查不修改；60 秒内达到 20 次即命中 DROP
DROP_RULE=("${MATCH[@]}" -m recent --name "$RECENT_NAME" --rsource --rcheck --seconds 60 --hitcount 20 -j DROP)
# 未超阈值：--set 写入/刷新源地址条目，再 DNAT 到后端；DNAT 是终止目标，后续规则不再检查
DNAT_RULE=("${MATCH[@]}" -m recent --name "$RECENT_NAME" --rsource --set -j DNAT --to-destination "${C2_HOST}:${C2_PORT}")

require_root() {
  if [[ "$(id -u)" -ne 0 ]]; then
    echo "E_PERM: 需要 root 权限" >&2
    exit 4
  fi
}

render() {
  # 输出只用于 iptables-restore --test 和人工复核；apply 用 iptables -I 保留机器上已有规则
  echo "*nat"
  echo ":PREROUTING ACCEPT [0:0]"
  echo ":INPUT ACCEPT [0:0]"
  echo ":OUTPUT ACCEPT [0:0]"
  echo ":POSTROUTING ACCEPT [0:0]"
  printf -- '-A PREROUTING %s\n' "${DROP_RULE[*]}"
  printf -- '-A PREROUTING %s\n' "${DNAT_RULE[*]}"
  echo "COMMIT"
}

apply_rules() {
  require_root
  install -d -m 0700 "$BACKUP_DIR"
  local backup="$BACKUP_DIR/iptables.$(date -u +%Y%m%dT%H%M%SZ).rules"
  iptables-save > "$backup"   # 完整备份当前所有表，恢复时用同一文件
  echo "已备份到 $backup"
  render > "$BACKUP_DIR/rules.v4"
  iptables-restore --test < "$BACKUP_DIR/rules.v4"   # 只解析与构建，不提交
  # 幂等：先删同名旧规则，再把 DROP 插到第 1 条、DNAT 插到第 2 条，保证先限速判断再转发
  iptables -w -t nat -D PREROUTING "${DROP_RULE[@]}" 2>/dev/null || true
  iptables -w -t nat -D PREROUTING "${DNAT_RULE[@]}" 2>/dev/null || true
  iptables -w -t nat -I PREROUTING 1 "${DROP_RULE[@]}"
  iptables -w -t nat -I PREROUTING 2 "${DNAT_RULE[@]}"
  if [[ "$ENABLE_FORWARD" == "1" ]]; then
    sysctl -w net.ipv4.ip_forward=1 >/dev/null
    # 只放行重定向器与 C2 之间的 TCP 443 双向流量，不放大范围转发
    iptables -w -I FORWARD 1 -i "$WAN_IF" -o "$LAN_IF" -p tcp -d "$C2_HOST" --dport "$C2_PORT" -m conntrack --ctstate NEW,ESTABLISHED -j ACCEPT
    iptables -w -I FORWARD 2 -i "$LAN_IF" -o "$WAN_IF" -p tcp -s "$C2_HOST" --sport "$C2_PORT" -m conntrack --ctstate ESTABLISHED -j ACCEPT
  fi
  echo "规则已应用；执行 $0 check 查看计数与 recent 列表"
}

delete_rules() {
  require_root
  iptables -w -t nat -D PREROUTING "${DNAT_RULE[@]}" 2>/dev/null || true
  iptables -w -t nat -D PREROUTING "${DROP_RULE[@]}" 2>/dev/null || true
  # 尝试删除跨主机转发规则；未启用时规则不存在，忽略失败
  iptables -w -D FORWARD -i "$WAN_IF" -o "$LAN_IF" -p tcp -d "$C2_HOST" --dport "$C2_PORT" -m conntrack --ctstate NEW,ESTABLISHED -j ACCEPT 2>/dev/null || true
  iptables -w -D FORWARD -i "$LAN_IF" -o "$WAN_IF" -p tcp -s "$C2_HOST" --sport "$C2_PORT" -m conntrack --ctstate ESTABLISHED -j ACCEPT 2>/dev/null || true
  if [[ -w "/proc/net/xt_recent/$RECENT_NAME" ]]; then
    echo / > "/proc/net/xt_recent/$RECENT_NAME" || true   # 清空列表，避免残留条目继续触发限速
  fi
}

show_state() {
  iptables -w -t nat -L PREROUTING -n -v --line-numbers
  if [[ -r "/proc/net/xt_recent/$RECENT_NAME" ]]; then
    echo "--- /proc/net/xt_recent/$RECENT_NAME ---"
    cat "/proc/net/xt_recent/$RECENT_NAME"
  fi
}

restore_rules() {
  require_root
  local file="${1:-}"
  if [[ -z "$file" || ! -f "$file" ]]; then
    echo "E_ARG: 用法: $0 restore <iptables-save 备份文件>" >&2
    exit 1
  fi
  iptables-restore --test < "$file"
  iptables-restore < "$file"
}

case "${1:-}" in
  render) render ;;
  apply) apply_rules ;;
  check) show_state ;;
  delete) delete_rules ;;
  restore) restore_rules "${2:-}" ;;
  *) echo "E_ARG: 用法: $0 {apply|render|check|delete|restore <file>}" >&2; exit 1 ;;
esac
```
条件：仅在自有、已授权的 Linux 重定向器上以 root 运行；`ALLOWED_NET` 只填隔离靶场客户端网段；`ENABLE_FORWARD=1` 仅当 `<C2_HOST>` 是另一台主机且需要内核转发时使用（会写 `net.ipv4.ip_forward=1`，清理时按记录恢复）；`--hitcount 20` 不超过默认 `ip_pkt_list_tot=20`，调高需改内核模块参数。
检测/噪声：规则本身不写日志；`iptables -t nat -L PREROUTING -n -v` 可看到 DROP 与 DNAT 规则计数，`/proc/net/xt_recent/c2x443` 列出当前源地址与命中次数；多个客户端共用同一 NAT 出口时会共享同一个源 IP 计数，60 秒内 20 次新连接后第 21 次起被丢弃，表现为客户端连接超时，需在靶场按 NAT 规模调整阈值。
以下为隔离网络命名空间的测试方式（三个命名空间模拟客户端、重定向器与 C2 后端，全部使用私有地址，不接触真实网络）；本机无 Linux `ip netns` 环境，未实际运行，仅按命令语法整理。
```bash
ip netns add cskf-cli; ip netns add cskf-redir; ip netns add cskf-c2
ip link add veth-cli type veth peer name veth-r1
ip link add veth-c2 type veth peer name veth-r2
ip link set veth-cli netns cskf-cli; ip link set veth-r1 netns cskf-redir
ip link set veth-c2 netns cskf-c2;   ip link set veth-r2 netns cskf-redir
ip -n cskf-cli addr add 10.66.0.2/24 dev veth-cli; ip -n cskf-cli link set veth-cli up; ip -n cskf-cli link set lo up
ip -n cskf-redir addr add 10.66.0.1/24 dev veth-r1; ip -n cskf-redir link set veth-r1 up
ip -n cskf-redir addr add 10.66.1.1/24 dev veth-r2; ip -n cskf-redir link set veth-r2 up; ip -n cskf-redir link set lo up
ip -n cskf-c2 addr add 10.66.1.2/24 dev veth-c2; ip -n cskf-c2 link set veth-c2 up; ip -n cskf-c2 link set lo up
# 在 cskf-c2 内启动自备 D04 服务端监听 10.66.1.2:8443；在 cskf-redir 内应用规则并开启转发
ip netns exec cskf-redir env WAN_IF=veth-r1 LAN_IF=veth-r2 ALLOWED_NET=10.66.0.2/32 \
  ENABLE_FORWARD=1 CSKF_C2_HOST=10.66.1.2 CSKF_C2_PORT=8443 ./redirector-iptables.sh apply
# 在 cskf-cli 内把 <DOMAIN> 解析到重定向器 10.66.0.1，验证 DNAT 到后端（证书校验仅在隔离靶场用 -k）
ip netns exec cskf-cli curl -k --resolve "lab.test:443:10.66.0.1" -A "cskf-lab-agent/1.0" \
  -o /dev/null -w '%{http_code}\n' "https://lab.test/api/v1/healthz"
ip netns exec cskf-redir ./redirector-iptables.sh check
# 结束后删除命名空间，同时移除其中的 veth、规则与 conntrack 条目
ip netns del cskf-cli; ip netns del cskf-redir; ip netns del cskf-c2
```
条件：仅在自备隔离测试虚拟机上执行；需要 `iproute2` 与 root；三台命名空间内的地址不得到达真实网络；单机回环验证也可用 `-i lo`、`ALLOWED_NET=127.0.0.1/32`、`C2_HOST=127.0.0.1`，但要另行确认 `route_localnet` 与回环路由，隔离性不如命名空间。
检测/噪声：命名空间内 veth 流量不经过物理网卡，不会出现在宿主机抓包或外部 IDS；`check` 中规则计数与 recent 列表只在命名空间内可见；删除命名空间即回收规则；若使用虚拟机，先打快照再测试，结束后回滚。
以下自检命令把 nginx 模板渲染到临时目录做语法与文件检查、导出 iptables 规则做解析检查，并用 `curl` 在回环或隔离地址上验证命中、UA/Host/SNI 未命中回退与限速；把上面的 nginx 配置保存为 `nginx.conf.in`、脚本保存为 `redirector-iptables.sh`。
```bash
# 1) 临时证书与临时配置，仅做 nginx -t，不安装、不 reload
TMPD=$(mktemp -d); mkdir -p "$TMPD/logs"
openssl req -x509 -newkey rsa:2048 -sha256 -days 1 -noenc \
  -keyout "$TMPD/server.key" -out "$TMPD/server.crt" \
  -subj "/CN=lab.test" -addext "subjectAltName=DNS:lab.test" 2>/dev/null
# 只替换 <...> 占位符与日志/pid 路径；不用 envsubst，避免替换 $host/$uri 等 nginx 变量
sed -e 's|<C2_HOST>|127.0.0.1|g' -e 's|<C2_PORT>|8443|g' -e 's|<URI>|/api/v1|g' \
    -e 's|<MAX_FRAME>|1048576|g' -e 's|<ALLOWED_UA>|cskf-lab-agent/1.0|g' \
    -e 's|<DOMAIN>|lab.test|g' -e 's|<DECOY_HOST>|decoy.lab.test|g' \
    -e "s|<TLS_CERT>|$TMPD/server.crt|g" -e "s|<TLS_KEY>|$TMPD/server.key|g" \
    -e "s|<TLS_CA>|$TMPD/server.crt|g" \
    -e "s|/var/log/nginx|$TMPD/logs|g" -e "s|/run/nginx.pid|$TMPD/nginx.pid|g" \
    nginx.conf.in > "$TMPD/nginx.conf"
nginx -t -c "$TMPD/nginx.conf" -p "$TMPD"
# 2) iptables 规则语法检查（Linux 重定向器上以 root 运行；render 与 apply 使用同一组规则）
./redirector-iptables.sh render > "$TMPD/rules.v4"
iptables-restore --test < "$TMPD/rules.v4"
# 3) 命中、UA 未命中、Host 不匹配、SNI 不匹配与限速；127.0.0.1 为回环，隔离虚拟机中改为重定向器地址
curl -sS --cacert "<TLS_CERT>" --resolve "<DOMAIN>:443:127.0.0.1" -A "<ALLOWED_UA>" \
  -o /dev/null -w 'hit %{http_code}\n' "https://<DOMAIN><URI>/healthz"
curl -sS --cacert "<TLS_CERT>" --resolve "<DOMAIN>:443:127.0.0.1" -A "curl/8.0" \
  -o /dev/null -w 'ua_miss %{http_code} %{redirect_url}\n' "https://<DOMAIN><URI>/healthz"
curl -sS --cacert "<TLS_CERT>" --resolve "<DOMAIN>:443:127.0.0.1" -A "<ALLOWED_UA>" \
  -H "Host: <DECOY_HOST>" -o /dev/null -w 'host_miss %{http_code} %{redirect_url}\n' \
  "https://<DOMAIN><URI>/healthz"
curl -sk --resolve "wrong.<DOMAIN>:443:127.0.0.1" -H "Host: <DOMAIN>" -A "<ALLOWED_UA>" \
  -o /dev/null -w 'sni_miss %{http_code} %{redirect_url}\n' "https://wrong.<DOMAIN><URI>/healthz"
for i in $(seq 1 25); do
  curl -sS --max-time 2 --cacert "<TLS_CERT>" --resolve "<DOMAIN>:443:127.0.0.1" -A "<ALLOWED_UA>" \
    -o /dev/null -w '%{http_code}\n' "https://<DOMAIN><URI>/healthz"
done | sort | uniq -c
# 4) 重定向器上的规则顺序/计数与 recent 列表
iptables -w -t nat -L PREROUTING -n -v --line-numbers
cat /proc/net/xt_recent/c2x443 2>/dev/null || true
rm -rf "$TMPD"
```
条件：`nginx -t` 可在无 root 时以临时目录前缀运行，但 `<TLS_CERT>`/`<TLS_KEY>`/`<TLS_CA>` 文件必须存在且可读；`iptables-restore --test` 需 root；`curl --cacert` 在自签证书时指向 `<TLS_CERT>`，若证书由实验 CA 签发则改指向 `<TLS_CA>`；错误 SNI 的 `-k` 只允许在隔离靶场使用；`--resolve` 只指向回环或隔离靶场地址。
检测/噪声：预期 `hit 200`（来自后端 `<URI>/healthz`）、`ua_miss 302`、`host_miss 302`、`sni_miss 302`；连续请求会触发 nginx `limit_req` 的 429，若启用了 iptables 规则还会在 20 次新连接后出现超时（curl 状态 `000`）；日志与 `xt_recent` 列表会留下测试记录，测试后清理。

校验：`bash -n redirector-iptables.sh`（GNU bash 5.x）；`nginx -t -c "$TMPD/nginx.conf" -p "$TMPD"`（nginx 1.24+，使用 `stream` 块时另核对 `nginx -V` 含 `--with-stream_ssl_preread_module`）；`iptables-restore --test < "$TMPD/rules.v4"`（iptables 1.8.x）；本机为 Windows，未安装 nginx/iptables，以上三项均未运行，仅文档核对；本机用 OpenSSL 3.5.7 在临时目录验证了证书生成命令并已删除临时文件。

## 预期行为与失败分支

正常链路：客户端连接 `https://<DOMAIN><URI>/...`，`SNI=<DOMAIN>`、`Host=<DOMAIN>`、UA 匹配 `<ALLOWED_UA>` 且路径在 `<URI>/` 下 → nginx 以 `<TLS_CERT>` 完成 TLS 终止 → 校验后端证书与 `<C2_HOST>` 名称 → 转发到 `<C2_HOST>:<C2_PORT>`；后端按 D04 返回 `/register` 200、`/poll` 204（无任务）或 200（有任务）、`/result` 202/200，鉴权或帧错误按 D04 原样透传（401 `E_AUTH`、413 `E_FRAME`、429 `E_RATE_LIMIT`、503 `E_INTERNAL` 等）；访问日志记录 `status`、`upstream_addr`、`upstream_status`。

| 情况 | 行为与结果 | 排查与处理 |
| --- | --- | --- |
| 后端不可达或超时 | `proxy_next_upstream error timeout http_502 http_503 http_504` 仅在 `upstream` 组有另一台可用服务器且尚未向客户端发送响应时重试；本卡上游只有 `<C2_HOST>:<C2_PORT>` 一条时没有“下一台”，连接被拒返回 502，连接/读取超时返回 504，后端返回的 503 原样透传；`POST` 在请求体发出后默认不重试 | 看 `error_log` 的 `connect() failed`、`upstream timed out`、`no live upstreams` 与访问日志的 `upstream_status`；检查安全组/路由与后端监听；确需故障切换时在 `upstream` 增加第二节点并设 `max_fails`/`fail_timeout`，同时注意 POST 重试可能重复提交 `/result` |
| TLS 证书不匹配 | 客户端不信任自签证书时报证书不受信；证书 SAN 不含 `<DOMAIN>` 或 SNI 与证书名不符时校验失败；nginx 校验后端 `<C2_HOST>` 证书失败时记录 `upstream SSL certificate verify error` 并返回 502 | 用 `openssl s_client -connect <重定向器>:443 -servername <DOMAIN> -showcerts` 检查对外证书；后端证书 SAN 必须是 `<C2_HOST>` 或同时覆盖 `<DOMAIN>`；把 `proxy_ssl_verify` 关掉只可作临时排障，不得留在正式配置 |
| UA 不命中回退 | UA 不匹配 `<ALLOWED_UA>`、`Host` 不等于 `<DOMAIN>`、`SNI` 不等于 `<DOMAIN>` 或路径不在 `<URI>/` 下时返回 302 到 `https://<DECOY_HOST>/`，不连接后端，访问日志 `status=302`、`upstream=-` | 核对 `map` 正则与请求头大小写（`~*` 不区分大小写）；确认 `<DECOY_HOST>` 是独立诱饵站，若它又指回本机同一 443 虚拟主机会形成 302 循环；检查客户端是否漏发 SNI（用 IP 直连通常无 SNI，会被当作未命中） |
| nginx 限流触发 | 单 IP 超过 `rate=5r/s` 加 `burst=10` 后由 `limit_req_status 429` 返回 429，`error_log` 记录 `limiting requests`；请求不会到达后端；这是 nginx 层 429，响应体不是 D04 的 `error` 信封；后端自己的 `/poll` 间隔限流则表现为 `upstream_status=429` | 访问日志按 `src`/`status` 统计 429；结合 D04 日志区分代理层 429 与后端 `E_RATE_LIMIT`；按真实客户端数量调整速率与 `burst`，不要把限流阈值设得比信标间隔更紧 |
| iptables recent 限速触发 | 同一源地址在 60 秒内新建连接达到 20 次时，下一条新连接命中 DROP 规则被丢弃，表现为客户端 TCP 连接超时/重置，`DROP` 规则计数增加；已有连接不受后续新连接计数影响 | `check` 查看两条规则计数与 `/proc/net/xt_recent/c2x443`；注意 NAT 后多客户端共享源 IP 会更快触发；调高阈值不得超过 `ip_pkt_list_tot` 默认 20，必要时改内核模块参数或按网段拆分 |
| iptables 规则顺序 | 必须是 DROP（`--rcheck`）在前、`--set` + DNAT 在后；若 DNAT 在前，包已被改写并终止匹配，限速规则永远不生效；脚本用 `-I PREROUTING 1` 与 `2` 保证顺序 | `iptables -t nat -L PREROUTING -n -v --line-numbers` 核对编号；机器上已有 PREROUTING 规则时，`-I` 会插到最前面覆盖同匹配规则，清理时用 `delete` 或恢复备份 |
| 端口占用 | nginx 启动或 reload 时若 80/443 已被其他进程占用，报 `bind() to 0.0.0.0:443 failed (98: Address already in use)`；`nginx -t` 只检查语法与文件，不检查端口占用；`stream` 与 `http` 同时监听 443 也会冲突；iptables DNAT 与本地 nginx 443 同时存在时，进入的 443 包先被 DNAT 改写，nginx 443 收不到流量 | `ss -lntp` 检查监听；重定向前先停掉占用的 Web 服务或改端口；两种 443 入口只保留一种；reload 失败时旧 worker 继续用旧配置服务，修正后再 reload |
| SNI 与 Host 不一致 | nginx 先按 SNI 选择虚拟主机，再由 `map $ssl_server_name` 与 `map $host` 要求两者都等于 `<DOMAIN>`；不一致时返回 302 回退，访问日志 `sni` 与 `host` 不同；缺失 SNI 时 `$ssl_server_name` 为空按不一致处理；缺失 `Host` 的 HTTP/1.0 请求 `$host` 可能回落到 `server_name`，此时仅靠 UA 仍可能命中，需额外校验 `$http_host` 非空 | 用不同 SNI/Host 组合的 `curl` 或 `openssl s_client` 复现；日志按 `sni`、`host` 分组统计不一致比例；域前置类流量（SNI 与 Host 分离）在本配置下会被回退 |
| 最大请求体超限 | 请求体超过 `client_max_body_size <MAX_FRAME>` 时 nginx 在转发前直接返回 413，后端收不到请求，因此不会返回 D04 的 `E_FRAME` 错误信封；未超限时后端按 D04 校验帧与信封 | 把两处上限设为同一 `<MAX_FRAME>`；若客户端依赖 D04 错误信封，可用 `error_page 413` 另行定制响应体；查看访问日志 `status=413` |
| 配置重载失败 | 修改配置后先 `nginx -t` 再 `nginx -s reload`；新配置语法错误、证书/信任文件不可读或新监听端口冲突时 reload 失败，master 保留旧配置继续服务；`reload` 只重读磁盘配置，不改变已建立的连接 | 查看 `error_log` 与命令退出码；修正后重新 `nginx -t` 与 reload；确认进程未退出并用 `curl` 复验命中与回退；变更前保存旧配置或快照以便回滚 |
| 后端返回 502/503/504 | 列入 `proxy_next_upstream` 的 5xx 在有下一台上游时才触发重试；无下一台时把对应状态返回客户端；若响应头已发出则无法再切换 | 对照访问日志 `upstream_status` 与后端日志；检查后端是否过载、关闭或证书错误；不要把 `non_idempotent` 当作默认修复 |
| IPv6 客户端 | 本卡 nginx 只写 IPv4 监听，iptables 脚本只操作 IPv4；IPv6 客户端会连接失败或被系统默认策略处理 | 需要 IPv6 时增加 `listen [::]:443 ssl`、对应 IPv6 地址记录，以及 `ip6tables` 或 nftables `inet` 规则并另行测试 |

## 对应检测观测

以下为写卡时按官方文档与库内检测资料整理的观测点；本机未运行 nginx/iptables，未在隔离靶场采集，具体命中条件需在靶场按 D15/D16 核对后回填。

- nginx 访问日志（本卡 `log_format redirector escape=json`）：字段包括 `ts`、`src`、`sni`、`host`、`method`、`uri`、`ua`、`status`、`upstream`、`upstream_status`、`bytes`、`rt`、`xff`。重点看：`status=302` 且 `upstream="-"` 的回退比例突然升高（扫描器 UA 不合规、Host/SNI 探测、路径遍历）；同一 `src` 短时间大量 302 或 429；`status=429` 与 `error_log` 的 `limiting requests` 对应代理层限流；`status=502/504`、`upstream_status=502/503/504` 或 `upstream="-"` 对应后端故障；`upstream_status=401/429` 对应后端鉴权失败或 D04 轮询限流；`uri` 集中在 `<URI>/poll`、`<URI>/result` 且时序呈周期性与信标一致。原始 UA 仅在受控靶场保留，长期保存前应做掩码或缩短保留期；`X-Forwarded-For`（日志字段 `xff`）是客户端可伪造的入站头，需与 `src` 对比，后端只能信任重定向器追加的最右一跳。
- nginx 错误日志（`redirector_error.log`，级别 `info`）：`limiting requests, excess: ...` 表示 `limit_req` 拒绝或延迟；`upstream timed out`、`connect() failed`、`no live upstreams` 表示上游不可达；`upstream SSL certificate verify error` 表示后端证书与 `<C2_HOST>` 不匹配；`SSL_do_handshake() failed` 表示客户端握手失败或 SNI/证书问题；`client intended to send too large body` 对应 413。错误日志与访问日志用时间戳和 `src` 关联。
- TLS 证书与 SNI：在外部观测点（代理、Zeek `ssl.log` 或抓包）看客户端 SNI 是否等于 `<DOMAIN>`、服务端证书 CN/SAN 是否与 SNI 一致、TLS 版本与 ALPN；使用 `stream` 透传时重定向器不终止 TLS，证书由后端提供，客户端校验失败会在客户端侧先出现；使用 HTTP 终止时重定向器固定出示 `<TLS_CERT>`，未知 SNI 也会先完成握手再收到 302，若配置了单独的 `ssl_reject_handshake on` 默认服务器则表现为握手失败而非 302。库内判据见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) §2.2（HTTP(S)/Malleable profile）、§2.3（TLS 指纹）、§2.5（域前置与重定向）。
- iptables 计数与 recent 列表：`iptables -t nat -L PREROUTING -n -v --line-numbers` 中 DROP 规则计数增长表示 `-m recent` 限速命中，DNAT 规则计数增长表示转发的新建连接数；`/proc/net/xt_recent/c2x443` 列出源地址、最近时间与命中计数，可和 nginx/后端日志按源 IP 关联；规则默认不写内核日志，需要额外审计时可在隔离靶场临时加 `-j LOG --log-prefix` 或依赖 conntrack/flow 日志，注意日志量与噪声。
- 上游 C2 日志：按 [server/API契约](../server/API契约.md) §1.7，后端 JSON Lines 记录 `http.request`、`auth.fail`、`poll.empty`、`poll.task`、`poll.rate_limit`、`result.complete` 等事件与 `request_id`；后端的 `remote_addr` 是重定向器地址而不是原始客户端，`X-Forwarded-For` 不被后端信任，需用 nginx 访问日志的 `rt`、`uri`、`ua`、`upstream_status` 与后端时间线交叉关联。链接 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 第四节可看 HTTP 路径、响应头、TLS 指纹与 mTLS 的观测前提；库内专门的 ATT&CK 映射条目写卡时回填。
- ATT&CK 归类：T1071.001（Application Layer Protocol: Web Protocols，HTTPS 承载轮询与结果）、T1573.002（Encrypted Channel: Asymmetric Cryptography，TLS 握手）、T1090（Proxy，重定向器作为入口代理）。误报来源：正常互联网扫描、CDN/健康检查也会产生 302/429 与异常 UA；共享 NAT 出口会集中触发限流；自签测试证书只在靶场出现，不能仅凭“证书不受信”定性。

## 清理与回滚

- 回滚 iptables：优先用脚本 `./redirector-iptables.sh delete` 按规则规格精确删除 DROP、DNAT 与可选的 FORWARD 规则，并清空 `/proc/net/xt_recent/c2x443`；删除时带上与 `apply` 相同的 `CSKF_C2_HOST`、`CSKF_C2_PORT`、`WAN_IF`、`ALLOWED_NET`、`LAN_IF`（否则规则规格匹配不到），再用 `iptables -t nat -L PREROUTING -n -v --line-numbers` 确认没有残留规则。若使用整表备份，先 `iptables-restore --test < /var/backups/cskf-redirector/iptables.<时间戳>.rules`，确认备份文件里的 `*nat`/`*filter` 链策略与备份时间点一致，再执行 `iptables-restore < 备份文件`；该操作会覆盖备份之后的所有 iptables 修改，只应在隔离靶场或确认无其他变更时使用。
- 恢复转发与默认策略前的核对：应用时若执行过 `sysctl -w net.ipv4.ip_forward=1`，先查当前值与快照/记录，确认原本是 `0` 后再 `sysctl -w net.ipv4.ip_forward=0`，不要影响其他业务转发；核对 `iptables-save` 与备份差异 `diff -u <(iptables-save) 备份文件` 应无输出；确认 INPUT/FORWARD 默认策略仍为预期值（如 `ACCEPT` 或原有 `DROP` 策略），不要为了排障把默认策略改成 `ACCEPT`；远程 SSH 管理时保留控制台或虚拟机快照，避免恢复规则时把自己锁在外面。
- 移除 nginx 站点并 reload：把安装到 nginx 配置目录的 `cskf-redirector.conf`（或合并进主配置的片段）删除或恢复为备份版本，先运行 `nginx -t`，再执行 `nginx -s reload`（systemd 管理时为 `systemctl reload nginx`）；确认 `error_log` 没有新的报错，`ss -lntp` 显示 80/443 不再由该站点监听；若为该靶场单独启动了 nginx，停止并移除对应服务单元。
- 删除临时证书、密钥与日志：删除 `<TLS_CERT>`、`<TLS_KEY>`、自签或实验 CA 的临时文件、测试用 `$TMPD` 目录，以及 `/var/log/nginx/redirector_access.log`、`/var/log/nginx/redirector_error.log`、`/var/log/nginx/redirector_stream.log` 和自检产生的日志；清空 `BACKUP_DIR` 中的规则备份与 `rules.v4`（如需保留审计记录，先脱敏后另存到受控位置）；删除 `nginx.conf.in` 等临时模板副本；检查 shell 历史与环境变量中没有残留的占位符替换值、令牌或私钥路径。
- 网络命名空间与虚拟机：执行 `ip netns del cskf-cli; ip netns del cskf-redir; ip netns del cskf-c2` 删除测试命名空间及其 veth 与规则；若使用虚拟机，回滚到测试前快照最彻底，并在回滚后确认没有遗留的 443/80 监听、iptables 规则、`/proc/net/xt_recent` 条目与临时证书。
- 复验：`nginx -t`（若配置仍在）、`ss -lntp`、`iptables -t nat -S PREROUTING`、`iptables-save` 与备份一致、`curl --cacert` 访问原地址应连接失败或不再返回后端响应；确认仓库内没有证书、私钥、日志与测试输出。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与代码注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、配置注入、错误短码与交付检查清单。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：HTTP 通道的信封与编码约定。
- [自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：`/register`、`/poll`、`/result`、`/healthz` 的请求响应、状态码、长轮询与日志字段。
- [控制通道与远程任务代码卡 README](../README.md)：本目录导航与 R-C2X-11 的需求行说明。
- [健康检查与失败切换脚本.md](健康检查与失败切换脚本.md)：多后端主动健康检查、nginx/HAProxy 摘挂后端与本卡静态过滤配置的衔接。
- [重定向器生命周期与域名证书分类.md](重定向器生命周期与域名证书分类.md)：重定向器生命周期状态机与证书分类，说明本卡在上线/退役流程中的位置。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)：§2.2、§2.3、§2.5 的 HTTP(S)、TLS 指纹与重定向观测点。
- [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)：第四节检测关联与观测前提。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-11 需求行与使用说明。

### 官方文档与标准（已核对，取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| nginx：ngx_http_map_module | <https://nginx.org/en/docs/http/ngx_http_map_module.html> | `map` 语法与 `http` 上下文、字符串不区分大小写、`~`/`~*`、`default`、`hostnames`、值可含变量 |
| nginx：ngx_http_proxy_module | <https://nginx.org/en/docs/http/ngx_http_proxy_module.html> | `proxy_pass`（带/不带 URI 与变量语义）、`proxy_next_upstream` 默认值与各条件、`proxy_set_header` 继承规则、`proxy_http_version` 默认值变化 |
| nginx：ngx_http_core_module | <https://nginx.org/en/docs/http/ngx_http_core_module.html> | `location` 匹配顺序与 `^~`/`=`、`server_name` 优先级、`listen` 的 `ssl`/`default_server`、`client_max_body_size` 与 413、`error_page` |
| nginx：ngx_http_rewrite_module | <https://nginx.org/en/docs/http/ngx_http_rewrite_module.html> | `if` 上下文、条件语法、`return` 与 `rewrite ... last/break`、`if` 生成独立配置的说明 |
| nginx Wiki：If is Evil | <https://raw.githubusercontent.com/nginxinc/nginx-wiki/master/source/start/topics/depth/ifisevil.rst> | `location` 内 `if` 只应使用 `return`/`rewrite ... last`，`proxy_pass`/`try_files` 在 `if` 中的问题 |
| nginx：ngx_http_ssl_module | <https://nginx.org/en/docs/http/ngx_http_ssl_module.html> | `ssl_certificate`/`ssl_certificate_key`、`ssl_protocols` 默认值、`$ssl_server_name`、`ssl_reject_handshake`（1.19.4） |
| nginx：ngx_http_log_module | <https://nginx.org/en/docs/http/ngx_http_log_module.html> | `access_log`、`log_format escape=json`、可用变量、`open_log_file_cache` |
| nginx：ngx_http_limit_req_module | <https://nginx.org/en/docs/http/ngx_http_limit_req_module.html> | `limit_req_zone`、`limit_req`、`burst`/`nodelay`、`limit_req_status` 默认 503、变量 `rate` 与 `sync` 属商业订阅 |
| nginx：ngx_stream_ssl_preread_module | <https://nginx.org/en/docs/stream/ngx_stream_ssl_preread_module.html> | `ssl_preread on`、`$ssl_preread_server_name`、按 SNI 选择 upstream 的示例、模块需 `--with-stream_ssl_preread_module` 构建 |
| nginx：ngx_stream_log_module、ngx_stream_proxy_module | <https://nginx.org/en/docs/stream/ngx_stream_log_module.html>、<https://nginx.org/en/docs/stream/ngx_stream_proxy_module.html> | stream `log_format`/`access_log`（默认 off）、`proxy_pass`、`proxy_connect_timeout`、`proxy_timeout` |
| nginx：Command-line parameters、Download | <https://nginx.org/en/docs/switches.html>、<https://nginx.org/en/download.html> | `-t` 测试配置、`-T` 输出配置、`-s reload`；2026-12-22 页面列出 stable 1.30.9、mainline 1.31.11、legacy 1.26.3 |
| F5：NGINX Open Source vs NGINX Plus/Enterprise 对比 | <https://www.f5.com/products/get-f5/nginx-open-source-vs-nginx-one-differences-in-features> | 主动健康检查、API 动态重配置、JWT/OIDC、集群同步等为商业能力；基础限流与反向代理开源可用 |
| iptables-extensions(8) | <https://ipset.netfilter.org/iptables-extensions.man.html> | `recent` 的 `--set`/`--rcheck`/`--update`/`--seconds`/`--hitcount`/`--rsource`、`ip_pkt_list_tot=20` 与 `ip_list_tot=100`、`/proc/net/xt_recent`、`DNAT` 仅限 nat 表 PREROUTING/OUTPUT 与 `--to-destination` 语法 |
| iptables(8)、iptables-restore(8) | <https://ipset.netfilter.org/iptables.man.html>、<https://man7.org/linux/man-pages/man8/iptables-restore.8.html> | iptables 1.8.x 的 `-t`/`-I`/`-D`/`-w`/`-L -v`；`iptables-restore -t/--test` 只解析与构建不提交、`-n/--noflush` 语义（man7 页面显示 iptables 1.8.13） |
| nftables man page | <https://netfilter.org/projects/nftables/manpage.html> | nat 链 `type nat hook prerouting priority dstnat`、`dnat to`、IPv6 `[addr]:port`、集合 `timeout`/`dynamic` 选项 |
| MITRE ATT&CK | <https://attack.mitre.org/techniques/T1071/001/>、<https://attack.mitre.org/techniques/T1573/002/>、<https://attack.mitre.org/techniques/T1090/> | T1071.001、T1573.002、T1090 的技术名称与归类 |

### 许可

本卡配置、脚本与说明为项目原创内容，采用 MIT 许可，编写日期 2026-12-22。引用的 nginx、F5、iptables、nftables、OpenSSL、MITRE ATT&CK 名称与文档归各自发布方所有，仅作出处标注，未复制其代码或正文。示例中的 `<DOMAIN>`、`decoy.lab.test`、`127.0.0.1`、`192.168.56.0/24`、`10.66.0.0/24`、`10.66.1.0/24` 均为保留测试名或隔离靶场地址，不含真实域名、服务器地址、令牌、凭据、证书与私钥。

取得日期：2026-12-22。
