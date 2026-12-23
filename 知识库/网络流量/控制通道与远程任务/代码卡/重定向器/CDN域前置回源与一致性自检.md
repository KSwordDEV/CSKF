# CDN 域前置回源配置与 Host/SNI 一致性自检（R-C2X-102）
语言/运行时：CDN 边缘配置（归一化 JSON 策略 `cdn-origin.json`）+ Bash 5.x 自检脚本（`selfcheck.sh`） ｜ 平台与架构：Linux x86_64 / WSL2（Bash、jq、OpenSSL、curl）；边缘侧为自有测试 CDN 账号的 443/tcp 入口与回源配置 ｜ 依赖与版本：`jq` 1.7+、`openssl` 3.5 LTS（3.2+ 兼容，`s_client`/`x509`）、`curl` 8.x、GNU coreutils；CDN 控制台需支持证书 SAN 管理、源站 Host/SNI、缓存 bypass、WAF 路径与 UA 规则、边缘访问日志、回源网段 ACL ｜ 前提与权限：仅自有 CDN 账号、自有测试域名与测试证书、已授权隔离靶场；CDN 已开启边缘访问日志；源站只允许 CDN 回源网段；本机可访问 `<EDGE_IP>` 的 443/tcp 并通过 `CURL_CA_BUNDLE` 信任测试 CA；不借用第三方站点 ｜ 动作：配置 `viewer_cert.san=<FRONT_HOST>`、`tls.min=TLSv1.2`、`origin.host=<C2_ORIGIN_HOST>`、`origin.host_header=<ALLOWED_ORIGIN_HOST>`、`origin.sni=<ORIGIN_SNI>`、`cache.mode=bypass`、`waf.allow` 仅 `<URI_PREFIX>` 与 UA `<UA_TOKEN>` 其余 403/404、源站回源 ACL；自检依次执行 `jq` 策略校验、`openssl s_client` 叶证书 SAN 与协议核对、允许 Host 的 200 探测、WAF 负例、未登记 Host 拒绝及 `<C2_ORIGIN_HOST>` 经边缘直连拒绝 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<EDGE_IP>`、`<FRONT_HOST>`、`<ALLOWED_HOST>`、`<UNLISTED_HOST>`、`<C2_ORIGIN_HOST>`、`<ALLOWED_ORIGIN_HOST>`、`<ORIGIN_SNI>`、`<URI_PREFIX>`、`<UA_TOKEN>` ｜ 证据状态：文档核对

## 用途与边界

本卡面向防守方与学习者，在**自有 CDN 测试账号**和隔离靶场中复现并核对一条受控的 CDN 回源策略：边缘证书 SAN 只包含前置域 `<FRONT_HOST>`，TLS 最低版本为 TLSv1.2；WAF 只放行与 `<URI_PREFIX>` 和 UA 令牌 `<UA_TOKEN>` 同时匹配的请求，其余返回 403/404；边缘按 `origin.host=<C2_ORIGIN_HOST>` 连接源站，回源时发送 `Host: <ALLOWED_ORIGIN_HOST>`、SNI `<ORIGIN_SNI>`，源站只接受 CDN 回源网段。配套脚本 `selfcheck.sh` 用四条自检命令验证：叶证书只含前置域；SNI=`<FRONT_HOST>` 且 `Host: <ALLOWED_HOST>` 的允许请求返回 200；把 Host 换成 `<UNLISTED_HOST>` 被拒绝（403/404/421）；把 `<C2_ORIGIN_HOST>` 直接解析到 `<EDGE_IP>` 并以 `Host: <ALLOWED_HOST>` 访问时仍被边缘拒绝，确认不存在意外域前置。

卡内的 CDN 配置是**供应商中立的归一化策略 JSON**（`cdn-origin.json`），部署到自有 CDN 账号时按该账号控制台的字段名逐项映射；它不是某一家 CDN 控制台的导出格式，也不包含真实域名、公网 IP、真实令牌、密钥或外部服务地址。全部默认值只用于隔离靶场：`front.lab.test`、`allowed.lab.test`、`origin.lab.test`、`unlisted.lab.test` 均为 `.test` 保留域名，`<EDGE_IP>` 默认回环 `127.0.0.1`，`origin.allow_cidrs` 默认只有 `127.0.0.1/32`；真实部署必须换成自有域名、自有测试证书与 CDN 供应商官方公布的**回源网段**，不得借用第三方站点或他人域名进行测试。`<UA_TOKEN>` 只从环境变量 `CSKF_UA_TOKEN` 注入，配置 JSON 只保存环境变量名引用；WAF 的 UA 与路径过滤不是身份认证，源站仍需按 [server/API契约](../server/API契约.md)（D04）校验自己的鉴权令牌与会话。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。同目录的 [Worker重定向与诱饵回退](Worker重定向与诱饵回退.md)（R-C2X-100）给出边缘过滤与诱饵回退的参考实现，[域前置Host与SNI分离](../transport/域前置Host与SNI分离.md)（R-C2X-66）给出客户端侧 SNI/Host 分离的观测口径，[nginx与iptables规则](../redirector/nginx与iptables规则.md) 给出自建重定向器的 nginx/iptables 对照；本卡聚焦 CDN 回源配置与边缘一致性自检，不重复客户端实现。

证据状态为 **`文档核对`**：归一化策略字段、自检命令与退出码按 R-C2X-102 清单行、D02 约定以及 OpenSSL/curl/jq 官方文档和 RFC 6066、RFC 9110、RFC 7540 静态核对；**未在真实 CDN 账号部署、未收集边缘访问日志、未在本机执行 `selfcheck.sh`**，因此不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **客户端到边缘的两层名字**。客户端用 `--resolve <FRONT_HOST>:443:<EDGE_IP>` 把 `<FRONT_HOST>` 固定到测试边缘，TLS ClientHello 的 SNI 和 HTTP URL 主机名都是 `<FRONT_HOST>`，证书按 `<FRONT_HOST>` 校验；HTTP 层再显式发送 `Host: <ALLOWED_HOST>`。只有边缘同时登记了这对“SNI/证书主体 + Host”组合，请求才会被放行并回源到 `<C2_ORIGIN_HOST>`；`<UNLISTED_HOST>` 不在允许清单内，必须返回 403/404/421。用 `curl --resolve` 而不是改写系统 hosts/DNS，可以避免残留解析记录，也让自检不触碰本机共享状态。

2. **边缘证书 SAN 只含前置域，且最低 TLS 1.2**。`viewer_cert.san` 必须恰好是 `["<FRONT_HOST>"]`：不接受通配符 SAN、不接受同时包含 `<ALLOWED_ORIGIN_HOST>`、`<C2_ORIGIN_HOST>` 的多域名证书，也不接受回退到仅 CN 匹配。多域名或通配符证书会让以 `<C2_ORIGIN_HOST>` 为 SNI 的握手也能通过证书主机名校验，从而削弱“无意外域前置”的边界；证书轮换或新增别名时必须重新运行 SAN 检查。`tls.min=TLSv1.2` 在归一化配置中写为 `viewer_cert.min_tls`；脚本用 `openssl s_client -brief` 读取实际协商协议，只接受 `TLSv1.2` 与 `TLSv1.3`。

3. **回源腿的 Host Header 与 SNI 要分别对齐源站**。边缘回源连接目标取 `origin.host=<C2_ORIGIN_HOST>`，在 TLS 握手时发送 `origin.sni=<ORIGIN_SNI>`，HTTP 请求携带 `origin.host_header=<ALLOWED_ORIGIN_HOST>`。源站证书的 SAN 必须覆盖 `<ORIGIN_SNI>`，源站虚拟主机必须接受 `<ALLOWED_ORIGIN_HOST>`；三者默认同为 `origin.lab.test`，生产若拆分为“连接名/证书名/业务 Host”不同值，要分别核对。`origin.tls_verify=true` 保持边缘对源站证书链与主机名的校验，禁止为排障改成关闭校验。若源站收到 SNI 与 Host 不一致且不能服务，会返回 421 或直接断连，边缘日志表现为回源 4xx/5xx。

4. **WAF 只列两条允许条件，其余默认拒绝**。`waf.allow` 只允许 `path_prefix=<URI_PREFIX>` 与 `user_agent_contains=<UA_TOKEN>` 两个匹配器，`default_action=deny`，不匹配路径返回 404、其余拒绝返回 403，SNI/Host 组合不匹配返回 421。路径前缀必须是完整段边界或已选足够独特的前缀，避免 `<URI_PREFIX>` 为 `/api/v1` 时一并放行 `/api/v10/...`；UA 令牌按区分大小写的包含匹配即可，只是降低噪声的过滤片段，不能代替源站鉴权。`<UA_TOKEN>` 只从 `CSKF_UA_TOKEN` 环境变量读取，长度 16–256、字符集 `[A-Za-z0-9._-~]`；不写进 JSON、不放在命令行参数（进程列表可见）、不写日志；测试结束轮换或吊销。

5. **缓存必须 bypass，源站只允许回源网段**。控制通道路径（register/poll/result 一类）与探针路径不得被 CDN 缓存，`cache.mode=bypass` 要在该站点或路径规则上落地，否则不同请求、不同会话或不同 Host 的响应可能被缓存串用；同时避免缓存 301/302 与错误页掩盖真实状态。源站安全组/主机防火墙/反向代理只允许 CDN 供应商官方公布的**回源网段**访问 443，默认拒绝其他来源；`origin.allow_cidrs` 是归一化策略中的清单占位，不是自动同步的防火墙规则，须在源站侧单独落地并用回源日志核对。`allow_cidrs` 不得出现 `0.0.0.0/0` 或 `::/0`，也不得把客户端网段与本机回环当成生产回源网段。

6. **边缘访问日志是主要观测面**。启用边缘访问日志并至少保留 `ts`、`edge_ip`、`sni`、`host`、`status`、`origin_status`、`method`、`uri_path`、`ua_present` 与请求标识；不要在日志中记录完整 UA 令牌、Cookie、Authorization 或请求体。检测重点是：同一请求 `sni` 与 `host` 不一致且不属于已登记组合、421 Misdirected Request、WAF 403、回源 5xx、`edge_ip` 上出现以未登记 Host 或 `<C2_ORIGIN_HOST>` 为 SNI 的握手、以及证书 SAN/主体在轮换前后变化。自检脚本输出的 JSON Lines 只用于本地核对，不是 CDN 边缘日志，不能替代真实日志采集。

7. **“无意外域前置”的判定**。把 `<C2_ORIGIN_HOST>` 解析到 `<EDGE_IP>` 再带 `Host: <ALLOWED_HOST>` 访问，期望在 TLS 层（证书 SAN 不含 `<C2_ORIGIN_HOST>`，curl 常见退出码 60）或 HTTP 层（400/403/404/421）被拒绝；只要返回 2xx/3xx 就说明边缘存在未登记的 SNI/Host 放行路径，必须按 `E_VERIFY` 失败处理。自检中的允许探测、未登记 Host 探测与直连探测都带同一 `<UA_TOKEN>` 和路径，避免把“UA 或路径被 WAF 拦截”误判成“Host/SNI 校验生效”；如果允许探测返回 403，先检查 UA 令牌、路径前缀与 `CURL_CA_BUNDLE`，不要直接改 WAF 放行全部。

8. **自检范围与失败停止**。`selfcheck.sh --selftest` 只做配置 JSON、策略字段、占位符格式与令牌格式校验，不调用 OpenSSL/curl、不建连、不改 hosts/DNS；正式运行只发少量只读 `GET <URI_PREFIX>/probe` 与负例请求，检查失败立即退出（不重试、不批量扫描），临时文件由 `mktemp -d` 创建并在 `EXIT` 清除。所有请求只指向 `<EDGE_IP>:443`，不解析公网域名、不访问第三方站点；`curl` 失败按 D02 区分为超时、网络、证书校验或 HTTP 状态码错误，不允许把网络失败当作 0 退出。

## 配置、占位符与日志

本卡用到的 D02 固定占位符为 `<CONFIG_FILE>` 与 `<LOG_LEVEL>`；其余 9 个来自 R-C2X-102 清单行的本卡扩展占位符（`<EDGE_IP>`、`<FRONT_HOST>`、`<ALLOWED_HOST>`、`<UNLISTED_HOST>`、`<C2_ORIGIN_HOST>`、`<ALLOWED_ORIGIN_HOST>`、`<ORIGIN_SNI>`、`<URI_PREFIX>`、`<UA_TOKEN>`）按 D02 同一命名规则在卡内声明，跨卡复用前由维护者登记到 D02 第 2 节并同步 D18 术语表。`<UA_TOKEN>` 为 secret，只从 `CSKF_UA_TOKEN` 注入，不写入 JSON、命令行、日志或提交记录。

| 占位符 | 类型与靶场默认值 | JSON / 配置键 | 环境变量 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cdn-origin.json`（D02 规则；显式指定不存在退出 1） | 入口，不在 JSON 内 | `CSKF_CONFIG` | `--config` | 归一化 CDN 策略文件；≤1 MiB、UTF-8 无 BOM、纯 ASCII、顶层对象、无重复键；本卡以该文件为被测对象，缺失按 `E_ARG` 退出 |
| `<LOG_LEVEL>` | enum，默认 `INFO`（D02） | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于阈值不写日志 |
| `<EDGE_IP>` | ip，默认 `127.0.0.1` | `viewer.edge_ip` | `CSKF_EDGE_IP` | `--edge-ip` | 自检固定解析到的自有边缘 IP；靶场为回环或隔离网段，不写公网真实 IP |
| `<FRONT_HOST>` | host，默认 `front.lab.test` | `viewer.front_host`、`viewer_cert.san[0]` | `CSKF_FRONT_HOST` | `--front-host` | 边缘 SNI、证书主体与允许探测 URL 主机；小写 FQDN，SAN 必须恰好只含此值 |
| `<ALLOWED_HOST>` | host，默认 `allowed.lab.test` | `viewer.allowed_host` | `CSKF_ALLOWED_HOST` | `--allowed-host` | 唯一允许的 HTTP `Host` 值；与 `<FRONT_HOST>` 可不同但必须由边缘显式登记 |
| `<UNLISTED_HOST>` | host，默认 `unlisted.lab.test` | `viewer.unlisted_host` | `CSKF_UNLISTED_HOST` | `--unlisted-host` | 未登记 Host 负例；必须与 `<FRONT_HOST>`、`<ALLOWED_HOST>` 不同，期望 403/404/421 |
| `<C2_ORIGIN_HOST>` | host，默认 `origin.lab.test` | `origin.host` | `CSKF_C2_ORIGIN_HOST` | `--origin-host` | 边缘回源连接目标；也作为直连边缘负例的 SNI/URL 主机，必须与 `<FRONT_HOST>` 不同 |
| `<ALLOWED_ORIGIN_HOST>` | host，默认 `origin.lab.test` | `origin.host_header` | `CSKF_ALLOWED_ORIGIN_HOST` | `--allowed-origin-host` | 边缘回源时发给源站的 `Host`；源站虚拟主机与证书/业务配置须接受该值 |
| `<ORIGIN_SNI>` | host，默认 `origin.lab.test` | `origin.sni` | `CSKF_ORIGIN_SNI` | `--origin-sni` | 边缘回源 TLS 的 SNI；源站证书 SAN 必须覆盖此值 |
| `<URI_PREFIX>` | string，默认 `/api/v1` | `waf.uri_prefix`、`waf.allow[0].value` | `CSKF_URI_PREFIX` | `--uri-prefix` | 唯一允许的路径前缀；以 `/` 开头，1–256 字符，仅 `[A-Za-z0-9._~/-]`，不含 `//`、`?`、`#`、空格 |
| `<UA_TOKEN>` | secret，无默认值（必填） | 仅引用 `waf.allow[1].value_env="CSKF_UA_TOKEN"`，不存值 | `CSKF_UA_TOKEN`（仅此入口） | 不设命令行选项 | UA 必须包含的令牌；16–256 字符，仅 `[A-Za-z0-9._~-]`；不入配置、日志与提交记录；测试后轮换或吊销 |

合并顺序为命令行 > `CSKF_*` 环境变量 > JSON 字段 > 策略内默认值；`<UA_TOKEN>` 只能来自 `CSKF_UA_TOKEN`，`--config`/`CSKF_CONFIG` 缺失（即使使用默认路径）均按 `E_ARG` 退出 1，配置文件不可读退出 4（`E_PERM`）；JSON 空文件、超 1 MiB、BOM、非纯 ASCII 或语法错误退出 3（`E_JSON`）；JSON 策略字段不符合约束、SAN 列表不恰好等于 `["<FRONT_HOST>"]`、`min_tls` 低于 TLSv1.2、`cache.mode` 非 `bypass`、`waf.allow` 多于两条、`origin.tls_verify` 非 true、`access_log` 未启用或 `allow_cidrs` 含 `0.0.0.0/0`/`::/0` 退出 3（`E_VERIFY`）；合并后的占位符格式或令牌格式非法退出 1（`E_ARG`）。

隔离靶场 `cdn-origin.json` 示例（合法 JSON，可用 `jq -e . cdn-origin.json` 校验；所有域名均为 `.test` 保留名，`edge_ip` 与 `allow_cidrs` 只指回环，`waf.allow` 中的 `value_env` 只引用环境变量名，不含 `<UA_TOKEN>` 值）：

```json
{
  "profile": "cskf-cdn-origin-v1",
  "viewer": {
    "front_host": "front.lab.test",
    "allowed_host": "allowed.lab.test",
    "unlisted_host": "unlisted.lab.test",
    "edge_ip": "127.0.0.1"
  },
  "viewer_cert": {
    "san": ["front.lab.test"],
    "min_tls": "TLSv1.2"
  },
  "origin": {
    "host": "origin.lab.test",
    "port": 443,
    "host_header": "origin.lab.test",
    "sni": "origin.lab.test",
    "allow_cidrs": ["127.0.0.1/32"],
    "tls_verify": true
  },
  "cache": {
    "mode": "bypass"
  },
  "waf": {
    "default_action": "deny",
    "uri_prefix": "/api/v1",
    "ua_token_env": "CSKF_UA_TOKEN",
    "allow": [
      {
        "name": "uri_prefix_only",
        "match": "path_prefix",
        "value": "/api/v1"
      },
      {
        "name": "ua_token_only",
        "match": "user_agent_contains",
        "value_env": "CSKF_UA_TOKEN"
      }
    ],
    "deny_status": 403,
    "unmatched_path_status": 404,
    "sni_host_mismatch": "reject_with_421"
  },
  "access_log": {
    "enabled": true,
    "format": "jsonl",
    "fields": ["ts", "edge_ip", "sni", "host", "method", "uri_path", "ua_present", "status", "origin_status"]
  },
  "probe": {
    "allow_status": 200,
    "reject_statuses": [403, 404, 421]
  },
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用；把 `viewer.front_host` 等占位符替换为自有测试域名与测试证书对应的值，把 `origin.allow_cidrs` 改为 CDN 供应商官方公布的回源网段后再部署到自有测试账号；`CSKF_UA_TOKEN` 只在运行时注入，测试后轮换并删除临时配置；JSON 按 RFC 8259 不支持注释与尾随逗号。

检测/噪声：读取配置只访问本机文件，不产生网络流量；`policy.validated`/`config.loaded` 只记域名占位、路径前缀、日志级别、策略计数与 `ua_token_set=1`，不打印令牌、证书 DER 或私钥；配置更改在 CDN 账号审计日志或变更记录中可见，属于控制面配置变更而非请求流量。

自检脚本 `selfcheck.sh` 的 `stderr` 输出 D02 第 4 节 JSON Lines（UTF-8 无 BOM、单行一个对象、单条 ≤4 KiB、不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `cdn-selfcheck`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4），可选 `err`、`remote_addr`（`<EDGE_IP>:443`）、`bytes`（`curl` 的 `size_download`）、`duration_ms`（本脚本当前不写，保留 D02 字段位）。事件名：`fatal`、`policy.validated`、`config.loaded`、`selftest.begin`、`selftest.ok`、`tls.leaf_ok`、`http.allowed_failed`、`http.allowed_ok`、`http.waf_path_rejected`、`http.waf_path_failed`、`http.waf_ua_rejected`、`http.waf_ua_failed`、`http.unlisted_rejected`、`http.unlisted_failed`、`http.origin_bypass_rejected`、`http.origin_bypass_accepted`、`http.origin_bypass_error`、`http.origin_bypass_unexpected`、`run.ok`。

一条虚构的成功流程日志示例（时间戳与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"cdn-selfcheck","event":"policy.validated","session_id":"","task_id":"","rc":0,"msg":"policy fields valid: profile=cskf-cdn-origin-v1 waf_allow=2 cache_mode=bypass"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"cdn-selfcheck","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: front=front.lab.test allowed=allowed.lab.test origin=origin.lab.test origin_sni=origin.lab.test prefix=/api/v1 log_level=INFO ua_token_set=1"}
{"ts":"2026-12-23T08:00:00.340Z","level":"INFO","component":"cdn-selfcheck","event":"tls.leaf_ok","session_id":"","task_id":"","rc":0,"msg":"leaf SAN contains only front host; protocol=TLSv1.3 san_count=1","remote_addr":"127.0.0.1:443"}
{"ts":"2026-12-23T08:00:00.510Z","level":"INFO","component":"cdn-selfcheck","event":"http.allowed_ok","session_id":"","task_id":"","rc":0,"msg":"allowed Host with URI prefix and UA token returned 200","remote_addr":"127.0.0.1:443","bytes":16}
{"ts":"2026-12-23T08:00:00.680Z","level":"INFO","component":"cdn-selfcheck","event":"http.waf_path_rejected","session_id":"","task_id":"","rc":0,"msg":"path outside prefix rejected with status=404","remote_addr":"127.0.0.1:443","bytes":0}
{"ts":"2026-12-23T08:00:00.850Z","level":"INFO","component":"cdn-selfcheck","event":"http.waf_ua_rejected","session_id":"","task_id":"","rc":0,"msg":"request without UA token rejected with status=403","remote_addr":"127.0.0.1:443","bytes":0}
{"ts":"2026-12-23T08:00:01.020Z","level":"INFO","component":"cdn-selfcheck","event":"http.unlisted_rejected","session_id":"","task_id":"","rc":0,"msg":"unlisted Host rejected by edge with status=421","remote_addr":"127.0.0.1:443","bytes":0}
{"ts":"2026-12-23T08:00:01.190Z","level":"INFO","component":"cdn-selfcheck","event":"http.origin_bypass_rejected","session_id":"","task_id":"","rc":0,"msg":"origin host via edge rejected at tls/connection layer (curl_rc=60)","remote_addr":"127.0.0.1:443"}
{"ts":"2026-12-23T08:00:01.195Z","level":"INFO","component":"cdn-selfcheck","event":"run.ok","session_id":"","task_id":"","rc":0,"msg":"all CDN origin consistency checks passed"}
```

条件：仅在已授权隔离靶场运行自检时查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；可用 `jq -c .` 逐行校验；`--log-level DEBUG` 才会出现 DEBUG 级日志（本卡当前未写 DEBUG 事件）。

检测/噪声：日志为自检脚本自产记录，不是 CDN 边缘访问日志或系统遥测；`msg`、`err`、`remote_addr` 不含 `CSKF_UA_TOKEN`、Cookie、Authorization、证书 DER、私钥与真实主机信息；curl 负例与 WAF 拒绝会在自有 CDN 边缘日志中留下少量 403/404/421 噪声，靶场结束后删除导出副本。

| 退出码 | 短码 | 触发场景（`selfcheck.sh` 实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；正式自检的 TLS 证书、允许探测、两条 WAF 负例、未登记 Host 与源站直连拒绝检查全部通过 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`--log-level` 非枚举；`<EDGE_IP>` 非 IPv4、`<URI_PREFIX>` 非法、主机名非法、`<ORIGIN_HOST>` 等于 `<FRONT_HOST>` 或 `<UNLISTED_HOST>` 与已登记域重复；`CSKF_UA_TOKEN` 缺失或长度/字符集不符；配置文件缺失；允许探测返回 404（`E_NOT_FOUND`） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 边缘连接失败/重置、TLS 握手失败（非证书名错误）；curl 28 超时（`E_TIMEOUT`）；429（`E_RATE_LIMIT`）；5xx（`E_INTERNAL`）；缺少 `jq`/`openssl`/`curl` 或 `mktemp` 失败（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_FRAG` | JSON 空文件、超 1 MiB、BOM、非纯 ASCII、语法错误、顶层非对象（`E_JSON`）；策略字段不符、叶证书 SAN 不止前置域、协商协议低于 TLSv1.2、允许探测非 200（除按状态归类）、未登记 Host 返回 200、源站主机经边缘返回 2xx/3xx、curl 证书校验失败（60/51）、409（`E_FRAG`）、413（`E_FRAME`）、421（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | 配置文件存在但不可读；允许探测返回 401/403（`E_AUTH`，说明 WAF 拒绝或 Host/UA/路径配置不符） |

构建：本卡为配置与 Bash 脚本卡，无编译产物；`jq -e . cdn-origin.json >/dev/null && bash -n selfcheck.sh`（`jq` 1.7+、Bash 5.x）校验 JSON 语法与 shell 语法。

校验：`CSKF_UA_TOKEN=<测试令牌> bash selfcheck.sh --selftest`（只读校验策略 JSON、四层合并占位符与令牌格式，不调用 openssl/curl、不发网络请求、不改 hosts/DNS，期望 `stdout` 输出 `selftest ok: ... no_network=1` 且退出码 0）；正式探测在自有隔离边缘可达并设置 `CURL_CA_BUNDLE=<测试CA文件>` 后运行 `CSKF_UA_TOKEN=<测试令牌> bash selfcheck.sh --config ./cdn-origin.json`（期望全部检查通过、`stdout` 输出 `self-check ok: checks_passed=6 checks_failed=0 ... no_hosts_write=1`）。

## 代码单元

本卡按职责分为 9 段：`cdn-origin.json` 1 段（完整策略配置，JSON 不支持注释，说明写在紧邻正文），`selfcheck.sh` 8 段（按源码顺序排列，块首注释标注文件名与段序）。将 `selfcheck.sh` 的 8 段按序拼合、去掉每块首行的段标注注释，即得可独立运行的 Shell 脚本；各段块后紧跟 `条件：` 与 `检测/噪声：` 两行。

### 1. 归一化 CDN 回源与边缘策略配置

本段为 `cdn-origin.json` 第 1/1 段，给出完整可校验策略：边缘证书 SAN 只含 `<FRONT_HOST>`、最低 TLSv1.2；回源目标、回源 Host 与回源 SNI 分离配置且默认同为 `origin.lab.test`；缓存 bypass；WAF 只放行 `<URI_PREFIX>` 与 UA 令牌环境变量引用；源站回源网段限制为配置列表；开启 JSONL 边缘访问日志。部署时把各字段映射到自有 CDN 测试账号控制台，`allow_cidrs` 换成供应商官方回源网段，`CSKF_UA_TOKEN` 仅运行时注入。

```json
{
  "profile": "cskf-cdn-origin-v1",
  "viewer": {
    "front_host": "front.lab.test",
    "allowed_host": "allowed.lab.test",
    "unlisted_host": "unlisted.lab.test",
    "edge_ip": "127.0.0.1"
  },
  "viewer_cert": {
    "san": ["front.lab.test"],
    "min_tls": "TLSv1.2"
  },
  "origin": {
    "host": "origin.lab.test",
    "port": 443,
    "host_header": "origin.lab.test",
    "sni": "origin.lab.test",
    "allow_cidrs": ["127.0.0.1/32"],
    "tls_verify": true
  },
  "cache": {
    "mode": "bypass"
  },
  "waf": {
    "default_action": "deny",
    "uri_prefix": "/api/v1",
    "ua_token_env": "CSKF_UA_TOKEN",
    "allow": [
      {
        "name": "uri_prefix_only",
        "match": "path_prefix",
        "value": "/api/v1"
      },
      {
        "name": "ua_token_only",
        "match": "user_agent_contains",
        "value_env": "CSKF_UA_TOKEN"
      }
    ],
    "deny_status": 403,
    "unmatched_path_status": 404,
    "sni_host_mismatch": "reject_with_421"
  },
  "access_log": {
    "enabled": true,
    "format": "jsonl",
    "fields": ["ts", "edge_ip", "sni", "host", "method", "uri_path", "ua_present", "status", "origin_status"]
  },
  "probe": {
    "allow_status": 200,
    "reject_statuses": [403, 404, 421]
  },
  "log_level": "INFO"
}
```

条件：见卡头前提；仅用于自有 CDN 测试账号与隔离靶场，所有域名使用 `.test` 保留名，`edge_ip`/`allow_cidrs` 默认只指回环；部署前替换为自有测试域名、测试证书与供应商官方回源网段，测试后回滚。

检测/噪声：配置本身不发起网络请求；WAF 允许规则只保存环境变量名，不包含令牌值；策略文件与部署配置变更可在 CDN 控制台审计日志或版本记录中观察。

### 2. 脚本文件头、日志辅助与退出码映射

本段为 `selfcheck.sh` 第 1/8 段：给出 Bash 运行前提、固定常量、运行状态、`json_escape`/`utc_now`/`level_rank`/`emit_log`/`die`/`cleanup_tmp` 与 `http_status_class`/`curl_rc_fail`。日志严格使用 D02 固定字段，令牌与载荷不入日志；`die` 统一按 0–4 退出码终止，`EXIT` trap 清理临时目录。

```bash
#!/usr/bin/env bash
# selfcheck.sh 第 1/8 段：文件头、全局常量、JSON Lines 日志与退出码辅助
# 用途：R-C2X-102 CDN 域前置回源配置与 Host/SNI 一致性自检；仅用于自有 CDN 测试账号与隔离靶场。
# 输入：--config/CSKF_CONFIG 指向的 cdn-origin.json、CSKF_UA_TOKEN 注入的 UA 令牌、--selftest 或探测参数。
# 输出：stderr 上 D02 JSON Lines 日志；stdout 上汇总摘要；退出码 0–4 对应 D02 第 5.1 节。
# 依赖：Bash 5.x、jq 1.7+、OpenSSL 3.5 LTS（s_client/x509）、curl 8.x、GNU coreutils；不访问第三方站点。
set -u -o pipefail

# 固定组件名：所有本脚本日志的 component 字段统一取此值，便于与 CDN 边缘访问日志区分。
readonly COMPONENT="cdn-selfcheck"
# JSON 策略 profile：验证配置确实按本卡归一化字段书写，避免误用其他模板。
readonly EXPECTED_PROFILE="cskf-cdn-origin-v1"
# D02 第 2.4 节配置上限 1 MiB；超过按 E_JSON(3) 拒绝，避免读入超大文件。
readonly MAX_CFG_BYTES=1048576
# UA 令牌长度与字符集基线（D02 对 secret 的约束）；只用于校验，日志不输出其值。
readonly MIN_TOKEN_LEN=16
readonly MAX_TOKEN_LEN=256
# 默认配置文件名：本卡以 cdn-origin.json 为被测策略文件；命令行 --config 与 CSKF_CONFIG 优先。
readonly DEFAULT_CONFIG="./cdn-origin.json"
# 边缘固定使用 443/tcp，与清单行的 openssl/curl 自检命令一致；靶场把自有边缘监听在回环 443。
readonly EDGE_PORT="443"
readonly CURL_TIMEOUT_SECONDS="15"
readonly PROBE_SUFFIX="/probe"

# 运行状态：日志阈值、配置文件来源、模式开关与探测目标值；合并后写入对应字段。
LOG_LEVEL="INFO"
LOG_RANK=1
CONFIG_PATH="$DEFAULT_CONFIG"
CONFIG_EXPLICIT=0
SELFTEST=0
HELP=0
# 命令行显式覆盖值：只用关联数组存出现过的键，便于区分“未提供”与“提供空串”。
declare -A CLI_VAL=()
# 最终合并值：JSON 层由 jq 读取，命令行/环境变量层按 D02 优先级覆盖。
FRONT_HOST=""
ALLOWED_HOST=""
UNLISTED_HOST=""
ORIGIN_HOST=""
ORIGIN_HOST_HEADER=""
ORIGIN_SNI=""
EDGE_IP=""
URI_PREFIX=""
UA_TOKEN=""
# 临时目录由 mktemp -d 创建，清理函数在 EXIT 时删除证书与响应体缓存。
TMP_DIR=""
# 已通过检查计数，供最终摘要与 selftest 输出使用。
CHECKS_PASSED=0
CHECKS_FAILED=0

# json_escape：按 RFC 8259 转义日志字段中的反斜杠、双引号与控制字符；输入字符串，输出转义文本，无失败分支。
json_escape() {
  local s="$1"
  # 先转义反斜杠再转义双引号，顺序不能交换，否则会重复转义。
  s="${s//\\/\\\\}"
  s="${s//\"/\\\"}"
  # 把换行、回车、制表转为 JSON 短转义，保证每条日志只占一行。
  s="${s//$'\n'/\\n}"
  s="${s//$'\r'/\\r}"
  s="${s//$'\t'/\\t}"
  printf '%s' "$s"
}
# utc_now：生成 RFC 3339 UTC 毫秒时间戳（带 Z）；输入为系统时钟，输出固定格式文本，无失败分支。
utc_now() {
  # GNU date 的 %3N 为毫秒；时区固定 UTC，避免本地时区造成跨日志关联偏差。
  date -u '+%Y-%m-%dT%H:%M:%S.%3NZ'
}
# level_rank：把日志级别名映射为 0..3 阈值；未知级别返回 -1，调用方按 E_ARG 拒绝或过滤日志。
level_rank() {
  case "$1" in
    DEBUG) printf '0' ;;
    INFO) printf '1' ;;
    WARN) printf '2' ;;
    ERROR) printf '3' ;;
    *) printf '%s' '-1' ;;
  esac
}
# emit_log：按 D02 第 4 节向 stderr 写一行 JSON Lines；失败分支为级别过滤或输出失败，写失败不改退出码。
# 参数：level event rc msg [err] [remote_addr] [bytes]；可选参数为空或负值时省略对应字段，不写 null。
emit_log() {
  local level="$1" event="$2" rc="$3" msg="$4" err="${5:-}" remote="${6:-}" bytes="${7:--1}"
  local rank
  rank="$(level_rank "$level")"
  # 非法级别或低于当前阈值时不写日志，避免调试信息干扰受控输出。
  if [[ "$rank" -lt 0 || "$rank" -lt "$LOG_RANK" ]]; then return 0; fi
  # 固定字段按 D02 4.1 拼接；session_id/task_id 恒为空串，本卡不涉及会话与任务上下文。
  local line="{\"ts\":\"$(utc_now)\",\"level\":\"${level}\",\"component\":\"${COMPONENT}\",\"event\":\"${event}\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":${rc},\"msg\":\"$(json_escape "${msg:0:256}")\""
  # 可选 err 字段只在非空时加入，同样限长 256 字符并转义。
  if [[ -n "$err" ]]; then line+=",\"err\":\"$(json_escape "${err:0:256}")\""; fi
  # remote_addr 只写 IP:端口，不写 URL 查询串或 userinfo。
  if [[ -n "$remote" ]]; then line+=",\"remote_addr\":\"$(json_escape "$remote")\""; fi
  # bytes 为本次事件读写的字节数，0 也保留；非数字（默认 -1）省略。
  if [[ "$bytes" =~ ^[0-9]+$ ]]; then line+=",\"bytes\":${bytes}"; fi
  # 写 stderr；输出失败不改变程序退出码，避免日志重定向问题掩盖主检查结果。
  printf '%s}\n' "$line" >&2
}
# die：写 fatal 日志并以给定 D02 退出码结束进程；输入 code short detail，不返回。
die() {
  local code="$1" short="$2" detail="$3"
  # 先写 fatal 再退出，确保调用方能在日志中看到与退出码对应的短码。
  emit_log "ERROR" "fatal" "$code" "aborted" "${short}: ${detail}"
  exit "$code"
}
# cleanup_tmp：删除 mktemp 创建的临时目录；输入为全局 TMP_DIR，无返回值，失败不改变退出码。
cleanup_tmp() {
  # 仅当 TMP_DIR 非空且为目录时删除，避免误删当前目录或未初始化的空值。
  if [[ -n "${TMP_DIR:-}" && -d "$TMP_DIR" ]]; then rm -rf -- "$TMP_DIR"; fi
}
# EXIT trap 覆盖正常结束与 die 退出两种路径，确保证书/响应体临时文件不残留。
trap cleanup_tmp EXIT
# http_status_class：把 HTTP 状态码映射为 D02 退出码与短码；输出 "rc short" 供调用方决定退出或记录。
http_status_class() {
  local s="$1"
  case "$s" in
    200) printf '0 E_OK' ;;
    400) printf '1 E_ARG' ;;
    401|403) printf '4 E_AUTH' ;;
    404) printf '1 E_NOT_FOUND' ;;
    409) printf '3 E_FRAG' ;;
    413) printf '3 E_FRAME' ;;
    421) printf '3 E_VERIFY' ;;
    429) printf '2 E_RATE_LIMIT' ;;
    5??) printf '2 E_INTERNAL' ;;
    *) printf '2 E_NET' ;;
  esac
}
# curl_rc_fail：把 curl 非零退出码转为 D02 失败并直接 die；28 超时归 E_TIMEOUT，51/60 证书校验归 E_VERIFY。
curl_rc_fail() {
  local rc="$1" stage="$2" remote="$3"
  # 超时与证书校验失败单独归类，其余连接/DNS/TLS 握手失败统一归 E_NET(2)。
  if [[ "$rc" == "28" ]]; then
    die 2 E_TIMEOUT "${stage}: curl timeout (rc=28) remote=${remote}"
  elif [[ "$rc" == "60" || "$rc" == "51" ]]; then
    die 3 E_VERIFY "${stage}: TLS certificate validation failed (rc=${rc}) remote=${remote}"
  else
    die 2 E_NET "${stage}: curl failed (rc=${rc}) remote=${remote}"
  fi
}
```

条件：见卡头前提；本段只定义常量与函数，不读配置、不联网；`date` 需支持 `%3N`（GNU coreutils），`stderr` 需可写；日志写失败不改变退出码。

检测/噪声：无独立网络或文件行为，随主流程（配置校验、TLS 与 HTTP 自检）触发；`emit_log` 只在调用方产生事件时向 `stderr` 写单行 JSON Lines，不含令牌、Cookie、证书原文与响应体。

### 3. 命令行解析、配置路径解析与 JSON 语法读取

本段为 `selfcheck.sh` 第 2/8 段：`usage` 输出本卡选项与四层注入说明；`parse_args` 解析 `--config`、`--log-level`、各探测目标覆盖项、`--selftest` 与 `--help`，未知参数或缺值按 `E_ARG` 退出；`resolve_config_path` 按 `--config` > `CSKF_CONFIG` > 默认 `./cdn-origin.json` 定位文件并区分不存在（1）与不可读（4）；`load_config_file` 校验 1 MiB 上限、空文件、BOM、纯 ASCII 与顶层 JSON 对象，语法层失败统一归 `E_JSON`（3）。

```bash
# selfcheck.sh 第 2/8 段：命令行解析、配置路径解析与 JSON 语法读取
# usage：打印本卡自检脚本用法；无输入返回值，不读写配置、不发网络请求。
usage() {
  cat <<'EOF'
Usage: selfcheck.sh [options]
  --config <path>            归一化 CDN 策略 JSON（默认 ./cdn-origin.json；CSKF_CONFIG 可替代）
  --log-level <L>            DEBUG|INFO|WARN|ERROR
  --front-host <host>        覆盖 <FRONT_HOST>（仅重定向探测目标）
  --allowed-host <host>      覆盖 <ALLOWED_HOST>
  --unlisted-host <host>     覆盖 <UNLISTED_HOST>
  --origin-host <host>       覆盖 <C2_ORIGIN_HOST>
  --allowed-origin-host <h>  覆盖 <ALLOWED_ORIGIN_HOST>
  --origin-sni <host>        覆盖 <ORIGIN_SNI>
  --edge-ip <ipv4>           覆盖 <EDGE_IP>
  --uri-prefix <path>        覆盖 <URI_PREFIX>
  --selftest                 只校验配置与令牌格式，不联网、不读写 hosts/DNS
  --help                     打印本帮助
环境变量：CSKF_CONFIG、CSKF_LOG_LEVEL、CSKF_FRONT_HOST、CSKF_ALLOWED_HOST、CSKF_UNLISTED_HOST、
  CSKF_C2_ORIGIN_HOST、CSKF_ALLOWED_ORIGIN_HOST、CSKF_ORIGIN_SNI、CSKF_EDGE_IP、CSKF_URI_PREFIX、CSKF_UA_TOKEN
令牌：<UA_TOKEN> 只从 CSKF_UA_TOKEN 读取（16-256 字符 [A-Za-z0-9._~-]），不接受命令行与 JSON 存储。
EOF
}
# parse_args：解析命令行；输入 argv，输出 CLI_VAL、模式开关与配置路径来源；未知参数或缺值按 E_ARG(1) 退出。
parse_args() {
  # 逐个消费 argv；每个带值选项都在缺少下一个参数时立即失败，不继续联网。
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --help) HELP=1; shift ;;
      --selftest) SELFTEST=1; shift ;;
      --config)
        # --config 必须是显式非空路径；是否可读与是否存在由 resolve_config_path 处理。
        [[ $# -ge 2 && -n "$2" ]] || die 1 E_ARG "--config requires a non-empty value"
        CLI_VAL["config"]="$2"; CONFIG_EXPLICIT=1; shift 2 ;;
      --log-level)
        # 日志级别先保存到 CLI_VAL，枚举校验在合并阶段统一执行。
        [[ $# -ge 2 && -n "$2" ]] || die 1 E_ARG "--log-level requires a value"
        CLI_VAL["log_level"]="$2"; shift 2 ;;
      --front-host|--allowed-host|--unlisted-host|--origin-host|--allowed-origin-host|--origin-sni|--edge-ip|--uri-prefix)
        # 所有目标覆盖选项都需要非空值；空值会破坏 Host、SNI 或 --resolve 参数。
        [[ $# -ge 2 && -n "$2" ]] || die 1 E_ARG "$1 requires a non-empty value"
        case "$1" in
          --front-host) CLI_VAL["front_host"]="$2" ;;
          --allowed-host) CLI_VAL["allowed_host"]="$2" ;;
          --unlisted-host) CLI_VAL["unlisted_host"]="$2" ;;
          --origin-host) CLI_VAL["origin_host"]="$2" ;;
          --allowed-origin-host) CLI_VAL["allowed_origin_host"]="$2" ;;
          --origin-sni) CLI_VAL["origin_sni"]="$2" ;;
          --edge-ip) CLI_VAL["edge_ip"]="$2" ;;
          --uri-prefix) CLI_VAL["uri_prefix"]="$2" ;;
        esac
        shift 2 ;;
      *)
        # 未识别选项直接拒绝，防止拼写错误被静默忽略后误测错误目标。
        die 1 E_ARG "unknown argument: $1" ;;
    esac
  done
}
# resolve_config_path：按 --config > CSKF_CONFIG > 默认 ./cdn-origin.json 确定路径；输入无，输出全局 CONFIG_PATH。
resolve_config_path() {
  # 优先级按 D02 第 3.2 节：命令行显式路径最高，其次 CSKF_CONFIG，最后默认文件。
  if [[ -n "${CLI_VAL[config]:-}" ]]; then
    CONFIG_PATH="${CLI_VAL[config]}"; CONFIG_EXPLICIT=1
  elif [[ -n "${CSKF_CONFIG:-}" ]]; then
    CONFIG_PATH="$CSKF_CONFIG"; CONFIG_EXPLICIT=1
  else
    CONFIG_PATH="$DEFAULT_CONFIG"
  fi
  # 本卡以策略文件为被测对象：无论默认还是显式路径，缺失都按 E_ARG(1) 退出。
  if [[ ! -f "$CONFIG_PATH" ]]; then die 1 E_ARG "config not found: ${CONFIG_PATH}"; fi
  # 文件存在但不可读按权限错误退出 4，与 JSON 语法错误(3)区分。
  if [[ ! -r "$CONFIG_PATH" ]]; then die 4 E_PERM "config not readable: ${CONFIG_PATH}"; fi
}
# load_config_file：校验配置文件大小、BOM、纯 ASCII 与 JSON 对象语法；输入路径，无返回值，失败按 E_JSON(3) 退出。
load_config_file() {
  local bytes bom out
  # 先取字节数，拒绝空文件与超过 1 MiB 的输入，避免后续读取或解析占用过大。
  bytes="$(wc -c < "$CONFIG_PATH" | tr -d ' ')"
  if [[ "$bytes" -eq 0 ]]; then die 3 E_JSON "config file is empty"; fi
  if [[ "$bytes" -gt "$MAX_CFG_BYTES" ]]; then die 3 E_JSON "config exceeds 1 MiB"; fi
  # UTF-8 BOM 前 3 字节为 ef bb bf；od 输出去掉空格与换行后比较。
  bom="$(head -c 3 "$CONFIG_PATH" | od -An -tx1 | tr -d ' \n')"
  if [[ "$bom" == "efbbbf" ]]; then die 3 E_JSON "UTF-8 BOM is not allowed"; fi
  # 本卡配置字段均为 ASCII；出现非 ASCII 或控制字节时按非法文本拒绝，避免不可见字符混入域名。
  if LC_ALL=C grep -q '[^[:print:][:space:]]' "$CONFIG_PATH"; then
    die 3 E_JSON "config must be printable ASCII"
  fi
  # jq 只验证语法与顶层类型；字段语义由下一段策略校验负责，重复键/尾随内容由 jq 直接报错。
  if ! out="$(jq -e 'type == "object"' "$CONFIG_PATH" 2>&1)"; then
    die 3 E_JSON "invalid JSON or top level is not an object: $(printf '%s' "$out" | tr '\n' ' ' | cut -c1-120)"
  fi
}
```

条件：见卡头前提；`<CONFIG_FILE>` 为纯 ASCII JSON 对象且 ≤1 MiB；`--config`/`CSKF_CONFIG` 与默认路径都要求文件存在，缺失退出 1、不可读退出 4；本段不调用 OpenSSL/curl。

检测/噪声：仅 `CreateFileW` 等价的本地 `stat`/`head`/`wc`/`grep`/`jq` 只读访问配置目录，不产生网络流量或目标侧改动；错误信息只含路径与截断后的 jq 报错，不含令牌。

### 4. JSON 策略字段校验（jq 纯内存）

本段为 `selfcheck.sh` 第 3/8 段：`validate_policy` 用单次 `jq -e` 校验 `cdn-origin.json` 的完整语义——profile、边缘证书 SAN 恰好只含 `<FRONT_HOST>`、TLS 最低版本不低于 TLSv1.2、回源 Host/Host Header/SNI 与 `tls_verify`、缓存 `bypass`、WAF 仅两条允许规则且默认拒绝、边缘 JSONL 日志开启、探针期望状态与日志级别枚举合法、源站回源 CIDR 非空且不含 `0.0.0.0/0`/`::/0`。任一字段缺失、类型不符或约束不满足均按 `E_VERIFY`（3）退出。

```bash
# selfcheck.sh 第 3/8 段：JSON 策略字段校验（jq 纯内存）
# validate_policy：对 $CONFIG_PATH 做一次纯内存策略校验；输入无，成功无输出，失败按 E_VERIFY(3) 退出。
validate_policy() {
  local out brief
  # jq 先定义主机名、IPv4、URI 前缀、CIDR 四个校验函数，再对完整策略做布尔断言。
  # 任一字段缺失会使表达式报错或返回 false，同样按策略校验失败处理，不进入联网阶段。
  if ! out="$(jq -e '
    def is_host:
      type == "string" and (length >= 1 and length <= 253) and
      test("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$");
    def is_ipv4:
      type == "string" and
      test("^(25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])(\\.(25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])){3}$");
    def is_uri_prefix:
      type == "string" and (length >= 1 and length <= 256) and
      startswith("/") and (contains("//") | not) and
      test("^/[A-Za-z0-9._~/-]*$");
    def is_cidr:
      type == "string" and
      (split("/") as $p |
        ($p | length) == 2 and
        (($p[0] | split(".")) as $o |
          ($o | length) == 4 and
          all($o[]; test("^(25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])$"))) and
        ($p[1] | test("^(0|[1-9]|[12][0-9]|3[0-2])$")));
    . as $c |
    ($c | type) == "object" and
    ($c.profile == "cskf-cdn-origin-v1") and
    ($c.viewer | type) == "object" and
    ($c.viewer.front_host | is_host) and
    ($c.viewer.allowed_host | is_host) and
    ($c.viewer.unlisted_host | is_host) and
    ($c.viewer.edge_ip | is_ipv4) and
    ($c.viewer.front_host != $c.viewer.unlisted_host) and
    ($c.viewer.allowed_host != $c.viewer.unlisted_host) and
    ($c.viewer_cert | type) == "object" and
    ($c.viewer_cert.san == [$c.viewer.front_host]) and
    ($c.viewer_cert.min_tls == "TLSv1.2" or $c.viewer_cert.min_tls == "TLSv1.3") and
    ($c.origin | type) == "object" and
    ($c.origin.host | is_host) and
    ($c.origin.port == 443) and
    ($c.origin.host_header | is_host) and
    ($c.origin.sni | is_host) and
    ($c.origin.tls_verify == true) and
    ($c.viewer.front_host != $c.origin.host) and
    ($c.origin.allow_cidrs | type) == "array" and
    ($c.origin.allow_cidrs | length) >= 1 and
    ($c.origin.allow_cidrs | all(.[]; is_cidr)) and
    ($c.origin.allow_cidrs | index("0.0.0.0/0") == null) and
    ($c.origin.allow_cidrs | index("::/0") == null) and
    ($c.cache.mode == "bypass") and
    ($c.waf.default_action == "deny") and
    ($c.waf.uri_prefix | is_uri_prefix) and
    ($c.waf.ua_token_env == "CSKF_UA_TOKEN") and
    ($c.waf.allow | type) == "array" and
    ($c.waf.allow | length) == 2 and
    ([$c.waf.allow[] | select(.match == "path_prefix" and .value == $c.waf.uri_prefix and (.value_env == null))] | length) == 1 and
    ([$c.waf.allow[] | select(.match == "user_agent_contains" and .value_env == "CSKF_UA_TOKEN" and (.value == null))] | length) == 1 and
    ($c.waf.deny_status == 403 or $c.waf.deny_status == 404) and
    ($c.waf.unmatched_path_status == 403 or $c.waf.unmatched_path_status == 404) and
    ($c.waf.sni_host_mismatch == "reject_with_421") and
    ($c.access_log.enabled == true) and
    ($c.access_log.format == "jsonl") and
    ($c.probe.allow_status == 200) and
    ($c.probe.reject_statuses | type) == "array" and
    ($c.probe.reject_statuses | index(403) != null) and
    ($c.probe.reject_statuses | index(404) != null) and
    ($c.probe.reject_statuses | index(421) != null) and
    ($c.log_level == "DEBUG" or $c.log_level == "INFO" or $c.log_level == "WARN" or $c.log_level == "ERROR")
  ' "$CONFIG_PATH" 2>&1)"; then
    # 把 jq 报错压成单行并截断，避免把完整策略文本回显到日志；策略字段问题归 E_VERIFY(3)。
    brief="$(printf '%s' "$out" | tr '\n' ' ' | cut -c1-180)"
    die 3 E_VERIFY "policy validation failed: ${brief}"
  fi
}
```

条件：见卡头前提；配置已通过纯 ASCII、BOM 与 JSON 顶层对象检查；本段只做 jq 内存求值，不读取其他文件、不发网络请求；所有域名必须为小写 FQDN，`viewer_cert.san` 必须恰好为单元素数组 `["<FRONT_HOST>"]`。

检测/噪声：无独立系统行为，随主流程（配置加载与合并）触发；失败日志只含截断后的 jq 错误摘要，不含 `CSKF_UA_TOKEN` 或配置全文。

### 5. 四层取值合并、最终占位符与令牌格式校验

本段为 `selfcheck.sh` 第 4/8 段：`resolve_field` 按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 策略默认」读取单个值；`is_host`/`is_ipv4`/`is_uri_prefix` 复核覆盖后的格式；`merge_and_validate` 合并全部占位符与日志级别，只从 `CSKF_UA_TOKEN` 读取令牌并校验 16–256 字符与字符集，确认最终 `<FRONT_HOST>` 与配置证书 SAN、最终 `<URI_PREFIX>` 与 WAF 路径规则一致，并输出 `policy.validated`/`config.loaded` 日志（只记令牌已设置，不记其值）。

```bash
# selfcheck.sh 第 4/8 段：四层取值合并、最终占位符与令牌格式校验
# resolve_field：按 命令行 > CSKF_* 环境变量 > JSON 字段 读取单值；输入键名、jq 路径、环境变量名，输出字符串。
resolve_field() {
  local key="$1" jq_path="$2" env_name="$3" env_val
  # 命令行已提供时优先使用；空串在 parse_args 已拒绝。
  if [[ -n "${CLI_VAL[$key]:-}" ]]; then
    printf '%s' "${CLI_VAL[$key]}"; return 0
  fi
  # 用 printenv 读取环境变量，避免 set -u 下未设置变量触发间接展开错误；空串视为未设置。
  env_val="$(printenv "$env_name" 2>/dev/null || true)"
  if [[ -n "$env_val" ]]; then
    printf '%s' "$env_val"; return 0
  fi
  # 回退到 JSON 字段；字段缺失时输出空串，由 merge_and_validate 统一报 E_ARG。
  jq -r --arg p "$jq_path" 'getpath($p | split(".")) // empty' "$CONFIG_PATH"
}
# is_host：校验小写 FQDN（≤253 字符，标签 1–63，字符 [a-z0-9-]，首尾非连字符）；返回 0/1。
is_host() {
  local h="$1" re='^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$'
  # 显式检查长度并用 Bash ERE 匹配，不接受大写、端口、scheme 与路径。
  [[ ${#h} -ge 1 && ${#h} -le 253 && "$h" =~ $re ]]
}
# is_ipv4：校验点分十进制 IPv4 字面量，逐段检查 0–255；返回 0/1。
is_ipv4() {
  local ip="$1" re='^([0-9]{1,3}\.){3}[0-9]{1,3}$' o parts
  # 先匹配四段数字形状，再按点分段做数值范围检查。
  [[ "$ip" =~ $re ]] || return 1
  local IFS='.'
  read -r -a parts <<< "$ip"
  for o in "${parts[@]}"; do
    # 10# 强制十进制，避免 08/09 被当作八进制导致报错。
    ((10#$o <= 255)) || return 1
  done
}
# is_uri_prefix：校验 URI 前缀以 / 开头、长度 1–256、字符集合法且不含连续 //；返回 0/1。
is_uri_prefix() {
  local p="$1" re='^/[A-Za-z0-9._~/-]*$'
  # 连续 // 会改变 URL 解析含义，单独拒绝；?、#、空格由正则字符集排除。
  [[ ${#p} -ge 1 && ${#p} -le 256 && "$p" =~ $re && "$p" != *"//"* ]]
}
# merge_and_validate：合并全部配置层并校验最终格式；输入无，成功写日志，失败按 E_ARG(1) 或 E_VERIFY(3) 退出。
merge_and_validate() {
  local lr cut_front cut_prefix acl_count
  # 逐项合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 策略默认值。
  FRONT_HOST="$(resolve_field front_host viewer.front_host CSKF_FRONT_HOST)"
  ALLOWED_HOST="$(resolve_field allowed_host viewer.allowed_host CSKF_ALLOWED_HOST)"
  UNLISTED_HOST="$(resolve_field unlisted_host viewer.unlisted_host CSKF_UNLISTED_HOST)"
  EDGE_IP="$(resolve_field edge_ip viewer.edge_ip CSKF_EDGE_IP)"
  ORIGIN_HOST="$(resolve_field origin_host origin.host CSKF_C2_ORIGIN_HOST)"
  ORIGIN_HOST_HEADER="$(resolve_field allowed_origin_host origin.host_header CSKF_ALLOWED_ORIGIN_HOST)"
  ORIGIN_SNI="$(resolve_field origin_sni origin.sni CSKF_ORIGIN_SNI)"
  URI_PREFIX="$(resolve_field uri_prefix waf.uri_prefix CSKF_URI_PREFIX)"
  LOG_LEVEL="$(resolve_field log_level log_level CSKF_LOG_LEVEL)"
  # UA 令牌是 secret，只从 CSKF_UA_TOKEN 读取；不接受命令行（进程列表可见）或 JSON 存储。
  UA_TOKEN="${CSKF_UA_TOKEN:-}"
  # 对合并后的最终值做格式复核，防止命令行或环境变量覆盖绕过 JSON 策略校验。
  if ! is_host "$FRONT_HOST"; then die 1 E_ARG "FRONT_HOST must be a lowercase FQDN"; fi
  if ! is_host "$ALLOWED_HOST"; then die 1 E_ARG "ALLOWED_HOST must be a lowercase FQDN"; fi
  if ! is_host "$UNLISTED_HOST"; then die 1 E_ARG "UNLISTED_HOST must be a lowercase FQDN"; fi
  if ! is_host "$ORIGIN_HOST"; then die 1 E_ARG "C2_ORIGIN_HOST must be a lowercase FQDN"; fi
  if ! is_host "$ORIGIN_HOST_HEADER"; then die 1 E_ARG "ALLOWED_ORIGIN_HOST must be a lowercase FQDN"; fi
  if ! is_host "$ORIGIN_SNI"; then die 1 E_ARG "ORIGIN_SNI must be a lowercase FQDN"; fi
  if ! is_ipv4 "$EDGE_IP"; then die 1 E_ARG "EDGE_IP must be an IPv4 literal"; fi
  if ! is_uri_prefix "$URI_PREFIX"; then die 1 E_ARG "URI_PREFIX is invalid"; fi
  # 三个域必须保持分离：未登记 Host 不能与已允许域相同，源站域不能等于前置域。
  if [[ "$UNLISTED_HOST" == "$FRONT_HOST" || "$UNLISTED_HOST" == "$ALLOWED_HOST" ]]; then
    die 1 E_ARG "UNLISTED_HOST must differ from FRONT_HOST and ALLOWED_HOST"
  fi
  if [[ "$ORIGIN_HOST" == "$FRONT_HOST" ]]; then die 1 E_ARG "C2_ORIGIN_HOST must differ from FRONT_HOST"; fi
  # 最终前置域必须与策略内证书 SAN 一致，最终路径前缀必须与 WAF 路径规则一致，避免覆盖后测错对象。
  cut_front="$(jq -r '.viewer_cert.san[0]' "$CONFIG_PATH")"
  cut_prefix="$(jq -r '.waf.allow[] | select(.match == "path_prefix") | .value' "$CONFIG_PATH")"
  if [[ "$FRONT_HOST" != "$cut_front" ]]; then die 3 E_VERIFY "FRONT_HOST override differs from configured certificate SAN"; fi
  if [[ "$URI_PREFIX" != "$cut_prefix" ]]; then die 3 E_VERIFY "URI_PREFIX override differs from WAF path_prefix rule"; fi
  # 校验日志级别枚举并更新阈值，后续事件按最终级别过滤。
  lr="$(level_rank "$LOG_LEVEL")"
  if [[ "$lr" -lt 0 ]]; then die 1 E_ARG "LOG_LEVEL must be DEBUG/INFO/WARN/ERROR"; fi
  LOG_RANK="$lr"
  # 校验 UA 令牌长度与字符集；错误消息不回显令牌内容。
  if [[ -z "$UA_TOKEN" ]]; then die 1 E_ARG "CSKF_UA_TOKEN is required"; fi
  if [[ ${#UA_TOKEN} -lt "$MIN_TOKEN_LEN" || ${#UA_TOKEN} -gt "$MAX_TOKEN_LEN" || ! "$UA_TOKEN" =~ ^[A-Za-z0-9._~-]+$ ]]; then
    die 1 E_ARG "CSKF_UA_TOKEN format invalid (16-256 chars, [A-Za-z0-9._~-])"
  fi
  # 只统计回源网段数量用于日志，不展开完整 ACL；策略校验已排除 0.0.0.0/0 与 ::/0。
  acl_count="$(jq -r '.origin.allow_cidrs | length' "$CONFIG_PATH")"
  emit_log "INFO" "policy.validated" 0 "policy fields valid: profile=${EXPECTED_PROFILE} waf_allow=2 cache_mode=bypass origin_acl_count=${acl_count}"
  # 日志只记占位符与 ua_token_set=1，绝不打印 CSKF_UA_TOKEN 的值。
  emit_log "INFO" "config.loaded" 0 "config loaded: front=${FRONT_HOST} allowed=${ALLOWED_HOST} origin=${ORIGIN_HOST} origin_sni=${ORIGIN_SNI} prefix=${URI_PREFIX} log_level=${LOG_LEVEL} ua_token_set=1"
}
```

条件：见卡头前提；`CSKF_UA_TOKEN` 必须存在且格式合法，`<EDGE_IP>` 须为 IPv4；覆盖值须与策略内证书 SAN、WAF 路径规则一致；本段不发起网络请求。

检测/噪声：仅读取环境变量与 JSON 文件，不产生系统遥测；`config.loaded` 只写占位域名、路径、日志级别与 `ua_token_set=1`，不写令牌、证书或私钥。

### 6. 边缘叶证书 SAN 与最低 TLS 版本核对

本段为 `selfcheck.sh` 第 5/8 段：`require_tools` 确认 `jq`/`openssl`/`curl` 存在；`check_tls_leaf` 先以 `<FRONT_HOST>` 为 SNI 执行 `openssl s_client -connect <EDGE_IP>:443 -servername <FRONT_HOST> -brief`，确认握手成功且协商协议为 `TLSv1.2` 或 `TLSv1.3`，再导出证书链读取叶证书 SAN 扩展，要求 DNS SAN 集合恰好只有 `<FRONT_HOST>`（拒绝通配符、空 SAN、多域名与源站域名）。

```bash
# selfcheck.sh 第 5/8 段：边缘叶证书 SAN 与最低 TLS 版本核对
# require_tools：确认 jq/openssl/curl 可用；缺少依赖属环境内部错误，按 E_INTERNAL(2) 退出。
require_tools() {
  local t
  # 三个外部工具都在基线版本内；不在脚本内自动安装，避免联网或改动宿主环境。
  for t in jq openssl curl; do
    if ! command -v "$t" >/dev/null 2>&1; then die 2 E_INTERNAL "required tool not found: $t"; fi
  done
}
# check_tls_leaf：以 SNI=<FRONT_HOST> 握手并核对协商协议 ≥ TLSv1.2、叶证书 DNS SAN 只含 <FRONT_HOST>。
check_tls_leaf() {
  local brief="${TMP_DIR}/tls-brief.txt" chain="${TMP_DIR}/chain.pem" san_file="${TMP_DIR}/san.txt"
  local remote="${EDGE_IP}:${EDGE_PORT}" proto dns_list count errtext
  # 第一次握手用 -brief 取协议版本；标准输入接 /dev/null，不进入交互模式、不发送 HTTP 请求。
  if ! openssl s_client -connect "$remote" -servername "$FRONT_HOST" -brief </dev/null >"$brief" 2>&1; then
    # 握手失败可能是连接被拒、超时或对端拒绝该 SNI；统一归网络错误 2，不误判为通过。
    errtext="$(tail -n 2 "$brief" | tr '\n' ' ' | cut -c1-160)"
    die 2 E_NET "TLS handshake with SNI=${FRONT_HOST} failed: ${errtext}"
  fi
  # -brief 输出的 "Protocol version:" 后为协商版本；只接受 TLSv1.2/TLSv1.3，低于 tls.min 即失败。
  proto="$(awk '/Protocol version:/ {print $3; exit}' "$brief")"
  if [[ ! "$proto" =~ ^TLSv1\.[23]$ ]]; then
    die 3 E_VERIFY "negotiated protocol ${proto:-unknown} is below TLSv1.2"
  fi
  # 第二次握手导出证书链；部分版本在服务端直接关闭连接时返回非 0，但仍可能已输出证书，故先忽略退出码。
  openssl s_client -connect "$remote" -servername "$FRONT_HOST" -showcerts </dev/null >"$chain" 2>/dev/null || true
  # 没有 PEM 证书说明边缘未返回可解析证书；按校验失败退出 3，而不是只据 -brief 放行。
  if ! grep -q 'BEGIN CERTIFICATE' "$chain"; then
    die 3 E_VERIFY "edge presented no PEM certificate for SNI=${FRONT_HOST}"
  fi
  # 读取叶证书 SAN 扩展；无 SAN 或解析失败按 E_VERIFY，不能只凭 CN 放行。
  if ! openssl x509 -in "$chain" -noout -ext subjectAltName >"$san_file" 2>/dev/null; then
    die 3 E_VERIFY "leaf certificate has no readable subjectAltName extension"
  fi
  # 除 DNS 外若还有 IP/email/URI 等 SAN 项，同样视为“不只含前置域”，按 E_VERIFY 拒绝。
  if grep -Eq '(IP Address|email|URI|DirName):' "$san_file"; then
    die 3 E_VERIFY "leaf SAN contains non-DNS entries"
  fi
  # 提取所有 DNS: 项，去掉前缀与空白、转小写并排序去重；其他类型 SAN 不参与主机名匹配。
  dns_list="$(grep -o 'DNS:[^,]*' "$san_file" | sed 's/^DNS:[[:space:]]*//; s/[[:space:]]*$//' | tr 'A-Z' 'a-z' | sort -u || true)"
  # 统计非空 DNS SAN 数量；必须恰好 1 条且等于 FRONT_HOST，拒绝通配符与多域名。
  count="$(printf '%s\n' "$dns_list" | sed '/^$/d' | wc -l | tr -d ' ')"
  if [[ "$count" != "1" || "$dns_list" != "$FRONT_HOST" ]]; then
    die 3 E_VERIFY "leaf SAN must contain exactly FRONT_HOST; san_count=${count}"
  fi
  # 通过后只记录协议与 SAN 数量，不写证书 DER、私钥或完整证书链。
  CHECKS_PASSED=$((CHECKS_PASSED + 1))
  emit_log "INFO" "tls.leaf_ok" 0 "leaf SAN contains only front host; protocol=${proto} san_count=${count}" "" "$remote"
}
```

条件：见卡头前提；`<EDGE_IP>:443` 可达且自有边缘对 SNI `<FRONT_HOST>` 返回证书；OpenSSL 3.2+ 支持 `-brief` 与 `-ext subjectAltName`；本段只做 TLS 握手与证书读取，不发送 HTTP 请求。

检测/噪声：边缘访问日志或 TLS 终止日志可见来自自检主机的两次握手（一次 `-brief`、一次导出证书），SNI 为 `<FRONT_HOST>`；证书 SAN 不符时本地记 `fatal`（`E_VERIFY`），不修改任何文件或 CDN 配置。

### 7. 允许组合探测与 WAF 负例核对

本段为 `selfcheck.sh` 第 6/8 段：`probe_request` 用 `curl --resolve <host>:443:<EDGE_IP>` 固定边缘地址，带 `Host` 头与只读 `GET` 访问 `<URI_PREFIX>/probe`，从临时 0600 curl 配置读取 UA 令牌，避免令牌出现在进程参数；`check_allowed_probe` 对 SNI/URL=`<FRONT_HOST>`、`Host: <ALLOWED_HOST>`、合法 UA 与路径期望 200；`check_waf_negative` 验证路径移出 `<URI_PREFIX>` 与 UA 不含 `<UA_TOKEN>` 时均返回 403/404。失败按 D02 映射退出码，不重试。

```bash
# selfcheck.sh 第 6/8 段：允许组合探测与 WAF 负例核对
# probe_request：执行一次带 --resolve 的只读 HTTPS 探测；输入 resolve_host host_header ua_mode out_file path，输出 "rc code size"。
probe_request() {
  local resolve_host="$1" host_header="$2" ua_mode="$3" out_file="$4" path="$5"
  local url="https://${resolve_host}${path}" rc=0 raw="" code="000" size="0"
  local curlrc="${TMP_DIR}/curlrc"
  # 用数组保存 curl 参数：--resolve 固定 443 到 EDGE_IP，不修改 hosts/DNS；-o 丢弃响应体到受控临时文件。
  local -a args=(-sS --max-time "$CURL_TIMEOUT_SECONDS" --resolve "${resolve_host}:${EDGE_PORT}:${EDGE_IP}" -H "Host: ${host_header}" -o "$out_file" -w '%{http_code} %{size_download}')
  if [[ "$ua_mode" == "token" ]]; then
    # UA 令牌写入 0600 临时 curl 配置，避免出现在 curl 进程命令行；文件随 TMP_DIR 一同删除。
    if [[ ! -s "$curlrc" ]]; then
      if ! ( umask 077; printf 'user-agent = "%s"\n' "$UA_TOKEN" > "$curlrc" ); then
        printf '26 000 0\n'; return 0
      fi
      chmod 600 -- "$curlrc" 2>/dev/null || true
    fi
    args+=(--config "$curlrc")
  else
    # 负例使用固定的非令牌 UA，确保请求确实不带 CSKF_UA_TOKEN。
    args+=(-A "cskf-lab-unlisted-ua")
  fi
  # 先取 curl 退出码，再解析 -w 输出；stderr 丢弃以避免把连接调试信息混入 stdout。
  raw="$(curl "${args[@]}" "$url" 2>/dev/null)" || rc=$?
  # -w 输出形如 "200 16"；异常时保持默认 000 0，由调用方按 rc 或状态码判定。
  if [[ -n "$raw" ]]; then read -r code size <<< "$raw" || true; fi
  printf '%s %s %s\n' "$rc" "$code" "$size"
}
# check_allowed_probe：SNI/URL=<FRONT_HOST>、Host=<ALLOWED_HOST>、UA=<UA_TOKEN>、路径=<URI_PREFIX>/probe，期望 200。
check_allowed_probe() {
  local out rc code size body="${TMP_DIR}/allowed.body" remote="${EDGE_IP}:${EDGE_PORT}"
  # 允许组合必须同时满足 Host、路径前缀与 UA 令牌，缺一不可。
  out="$(probe_request "$FRONT_HOST" "$ALLOWED_HOST" token "$body" "${URI_PREFIX}${PROBE_SUFFIX}")"
  read -r rc code size <<< "$out"
  # curl 非零退出（连接、超时或证书校验）按 D02 退出码失败，不继续判断状态码。
  if [[ "$rc" != "0" ]]; then curl_rc_fail "$rc" "allowed probe" "$remote"; fi
  # 允许组合必须是 200；其他状态按 D02 表映射退出码与短码，并保留实际字节数。
  if [[ "$code" != "200" ]]; then
    local cls crc cshort
    cls="$(http_status_class "$code")"; crc="${cls%% *}"; cshort="${cls##* }"
    emit_log "ERROR" "http.allowed_failed" "$crc" "allowed probe expected 200; got ${code}" "${cshort}: HTTP ${code}" "$remote" "$size"
    die "$crc" "$cshort" "allowed probe returned HTTP ${code}"
  fi
  CHECKS_PASSED=$((CHECKS_PASSED + 1))
  emit_log "INFO" "http.allowed_ok" 0 "allowed Host with URI prefix and UA token returned 200" "" "$remote" "$size"
}
# check_waf_negative：验证 WAF 只放行 URI 前缀与 UA 令牌；两个负例都应返回 403/404，任一放行即 E_VERIFY(3)。
check_waf_negative() {
  local remote="${EDGE_IP}:${EDGE_PORT}" out rc code size allowed_path="${URI_PREFIX}${PROBE_SUFFIX}"
  # 负例 1：Host、UA 合法但路径不在 <URI_PREFIX> 下，期望 403 或 404。
  out="$(probe_request "$FRONT_HOST" "$ALLOWED_HOST" token "${TMP_DIR}/outside.body" "/cskf-not-allowed-probe")"
  read -r rc code size <<< "$out"
  if [[ "$rc" != "0" ]]; then curl_rc_fail "$rc" "outside-prefix probe" "$remote"; fi
  if [[ "$code" != "403" && "$code" != "404" ]]; then
    emit_log "ERROR" "http.waf_path_failed" 3 "path outside prefix expected 403/404; got ${code}" "E_VERIFY: HTTP ${code}" "$remote" "$size"
    die 3 E_VERIFY "path outside prefix returned HTTP ${code}"
  fi
  CHECKS_PASSED=$((CHECKS_PASSED + 1))
  emit_log "INFO" "http.waf_path_rejected" 0 "path outside prefix rejected with status=${code}" "" "$remote" "$size"
  # 负例 2：Host 与路径合法但 UA 不含令牌，期望 403 或 404。
  out="$(probe_request "$FRONT_HOST" "$ALLOWED_HOST" unlisted "${TMP_DIR}/badua.body" "$allowed_path")"
  read -r rc code size <<< "$out"
  if [[ "$rc" != "0" ]]; then curl_rc_fail "$rc" "bad UA probe" "$remote"; fi
  if [[ "$code" != "403" && "$code" != "404" ]]; then
    emit_log "ERROR" "http.waf_ua_failed" 3 "request without UA token expected 403/404; got ${code}" "E_VERIFY: HTTP ${code}" "$remote" "$size"
    die 3 E_VERIFY "request without UA token returned HTTP ${code}"
  fi
  CHECKS_PASSED=$((CHECKS_PASSED + 1))
  emit_log "INFO" "http.waf_ua_rejected" 0 "request without UA token rejected with status=${code}" "" "$remote" "$size"
}
```

条件：见卡头前提；请求只使用 `GET`、只指向 `<EDGE_IP>:443`，因 `--resolve` 不查询公共 DNS；边缘证书需被 `CURL_CA_BUNDLE` 或系统信任；WAF 负例假设边缘按策略返回 403/404，返回 421 或其他状态即视为配置不一致。

检测/噪声：边缘访问日志新增 4 条带 `URI_PREFIX/probe` 或 `/cskf-not-allowed-probe` 的测试请求，`ua_present` 可用于区分；`curl` 临时配置文件位于 `TMP_DIR`、权限 0600、退出时删除；日志仅记状态码与 `size_download`，不写响应体与令牌。

### 8. 未登记 Host 与源站主机经边缘直连拒绝核对

本段为 `selfcheck.sh` 第 7/8 段：`check_unlisted_host` 保持 SNI/URL=`<FRONT_HOST>`、路径与 UA 合法，仅把 `Host` 换成 `<UNLISTED_HOST>`，期望边缘返回 403/404/421；`check_origin_edge_reject` 把 `<C2_ORIGIN_HOST>` 解析到 `<EDGE_IP>`，以 `Host: <ALLOWED_HOST>` 访问同一路径，期望在 TLS/连接层或 HTTP 4xx 被拒绝（400/403/404/421），任何 2xx/3xx 都按 `E_VERIFY` 判定存在意外域前置路径。

```bash
# selfcheck.sh 第 7/8 段：未登记 Host 与源站主机经边缘直连拒绝核对
# check_unlisted_host：SNI=<FRONT_HOST>、Host=<UNLISTED_HOST>、UA 与路径合法；期望 403/404/421，200 即 E_VERIFY(3)。
check_unlisted_host() {
  local out rc code size cls crc cshort remote="${EDGE_IP}:${EDGE_PORT}"
  # 只改变 Host 头，其他条件与允许探测一致，确保拒绝来自 Host 允许清单而非 UA/路径。
  out="$(probe_request "$FRONT_HOST" "$UNLISTED_HOST" token "${TMP_DIR}/unlisted.body" "${URI_PREFIX}${PROBE_SUFFIX}")"
  read -r rc code size <<< "$out"
  if [[ "$rc" != "0" ]]; then curl_rc_fail "$rc" "unlisted Host probe" "$remote"; fi
  # 只接受 403/404/421 三种边缘拒绝信号；其他状态逐项归类并记录。
  case "$code" in
    403|404|421) ;;
    *)
      cls="$(http_status_class "$code")"; crc="${cls%% *}"; cshort="${cls##* }"
      emit_log "ERROR" "http.unlisted_failed" "$crc" "unlisted Host expected 403/404/421; got ${code}" "${cshort}: HTTP ${code}" "$remote" "$size"
      die "$crc" "$cshort" "unlisted Host returned HTTP ${code}" ;;
  esac
  CHECKS_PASSED=$((CHECKS_PASSED + 1))
  emit_log "INFO" "http.unlisted_rejected" 0 "unlisted Host rejected by edge with status=${code}" "" "$remote" "$size"
}
# check_origin_edge_reject：以 SNI/URL=<C2_ORIGIN_HOST>、Host=<ALLOWED_HOST> 访问边缘，确认不存在意外域前置。
check_origin_edge_reject() {
  local out rc code size remote="${EDGE_IP}:${EDGE_PORT}"
  # --resolve 把真实源站主机名固定到边缘 IP，curl 的 SNI 与 URL 主机名即 <C2_ORIGIN_HOST>。
  out="$(probe_request "$ORIGIN_HOST" "$ALLOWED_HOST" token "${TMP_DIR}/origin-bypass.body" "${URI_PREFIX}${PROBE_SUFFIX}")"
  read -r rc code size <<< "$out"
  # curl 非零（常见 60 证书主机名不匹配，或连接被重置）表示在 TLS/连接层已被边缘拒绝，记通过。
  if [[ "$rc" != "0" ]]; then
    CHECKS_PASSED=$((CHECKS_PASSED + 1))
    emit_log "INFO" "http.origin_bypass_rejected" 0 "origin host via edge rejected at tls/connection layer (curl_rc=${rc})" "" "$remote"
    return 0
  fi
  # HTTP 层仅 400/403/404/421 视为明确拒绝；2xx/3xx 说明边缘接受了该 SNI/Host 组合。
  case "$code" in
    400|403|404|421) ;;
    2??|3??)
      emit_log "ERROR" "http.origin_bypass_accepted" 3 "origin host via edge was not rejected: HTTP ${code}" "E_VERIFY: unexpected domain fronting path" "$remote" "$size"
      die 3 E_VERIFY "origin host via edge returned HTTP ${code}" ;;
    5??)
      emit_log "ERROR" "http.origin_bypass_error" 2 "edge returned 5xx for origin host probe: HTTP ${code}" "E_INTERNAL: HTTP ${code}" "$remote" "$size"
      die 2 E_INTERNAL "origin host via edge returned HTTP ${code}" ;;
    *)
      emit_log "ERROR" "http.origin_bypass_unexpected" 3 "origin host via edge returned unexpected HTTP ${code}" "E_VERIFY: HTTP ${code}" "$remote" "$size"
      die 3 E_VERIFY "origin host via edge returned HTTP ${code}" ;;
  esac
  CHECKS_PASSED=$((CHECKS_PASSED + 1))
  emit_log "INFO" "http.origin_bypass_rejected" 0 "origin host via edge rejected with HTTP ${code}" "" "$remote" "$size"
}
```

条件：见卡头前提；`<UNLISTED_HOST>` 与 `<ALLOWED_HOST>`、`<FRONT_HOST>` 不同，`<C2_ORIGIN_HOST>` 与 `<FRONT_HOST>` 不同且其 DNS 不被真实解析（脚本用 `--resolve` 固定到 `<EDGE_IP>`）；直连探测不带 `-k`，让证书 SAN 不含 `<C2_ORIGIN_HOST>` 时由 TLS 层直接失败。

检测/噪声：边缘访问日志应分别出现 `host=<UNLISTED_HOST>` 的 403/404/421，以及 `sni=<C2_ORIGIN_HOST>`、`host=<ALLOWED_HOST>` 的 TLS 失败或 400/403/404/421；若出现 200 或 3xx 说明存在意外域前置，需要立即检查证书 SAN、SNI/Host 允许清单与回源路由。本段只做单次探测，不重试、不扫描其他主机。

### 9. 只读自检、主流程编排与入口

本段为 `selfcheck.sh` 第 8/8 段：`run_selftest` 只输出策略与占位符摘要，不调用 OpenSSL/curl、不创建临时目录；`run_checks` 依次调用 TLS 证书、允许探测、WAF 负例、未登记 Host 与源站直连拒绝五组检查并输出汇总；`run` 按“解析参数 → 定位并读取配置 → 策略与占位符校验 → 自检或正式探测”编排；`main` 作为入口保证 `die` 的 `exit` 与 `EXIT` trap 生效。

```bash
# selfcheck.sh 第 8/8 段：只读自检、主流程编排与入口
# print_summary：向 stdout 输出一行可迁移的成功摘要；输入无，输出汇总行，不写文件。
print_summary() {
  # 摘要只含检查计数与占位符，明确标注 no_hosts_write=1，表明未修改 hosts/DNS。
  printf 'self-check ok: checks_passed=%d checks_failed=%d front=%s allowed=%s origin=%s sni=%s prefix=%s edge=%s no_hosts_write=1\n' \
    "$CHECKS_PASSED" "$CHECKS_FAILED" "$FRONT_HOST" "$ALLOWED_HOST" "$ORIGIN_HOST" "$ORIGIN_SNI" "$URI_PREFIX" "$EDGE_IP"
}
# run_selftest：只校验配置、策略字段与令牌格式；输入无，输出摘要与日志，不调用 openssl/curl、不建连。
run_selftest() {
  # 自检阶段只读本地配置与环境变量，不创建 TMP_DIR、不访问 <EDGE_IP>。
  emit_log "INFO" "selftest.begin" 0 "policy-only self-check begin (no network)"
  # stdout 摘要打印策略字段与 ua_token_set=1，不打印令牌值、证书或响应体。
  printf 'selftest ok: profile=%s front=%s allowed=%s unlisted=%s origin=%s origin_host_header=%s origin_sni=%s uri_prefix=%s edge_ip=%s log_level=%s ua_token_set=1 no_network=1\n' \
    "$EXPECTED_PROFILE" "$FRONT_HOST" "$ALLOWED_HOST" "$UNLISTED_HOST" "$ORIGIN_HOST" "$ORIGIN_HOST_HEADER" "$ORIGIN_SNI" "$URI_PREFIX" "$EDGE_IP" "$LOG_LEVEL"
  CHECKS_PASSED=$((CHECKS_PASSED + 1))
  emit_log "INFO" "selftest.ok" 0 "policy and placeholder formats valid; no network or hosts changes"
}
# run_checks：创建临时目录并依次执行五组联网检查；输入无，全部通过输出摘要，任一失败由 die 退出。
run_checks() {
  # 先确认外部工具存在，再创建受控临时目录；创建失败按 E_INTERNAL(2) 退出。
  require_tools
  TMP_DIR="$(mktemp -d)" || die 2 E_INTERNAL "mktemp -d failed"
  # 每组检查内部在首个失败点调用 die，EXIT trap 随即删除 TMP_DIR 中的证书与响应体。
  check_tls_leaf
  check_allowed_probe
  check_waf_negative
  check_unlisted_host
  check_origin_edge_reject
  # 全部通过后写 run.ok；CHECKS_FAILED 保持 0，摘要中的计数与 6 次通过对应。
  emit_log "INFO" "run.ok" 0 "all CDN origin consistency checks passed"
  print_summary
}
# run：主流程编排；解析参数后在 --help / --selftest / 正式探测三条路径间分流。
run() {
  # 先解析命令行，帮助路径不读取配置；--config 等显式覆盖写入 CLI_VAL。
  parse_args "$@"
  if [[ "$HELP" == "1" ]]; then usage; return 0; fi
  # 接着定位并读取 JSON，再做语义校验与四层合并；任何一步失败都按 D02 退出码终止。
  resolve_config_path
  load_config_file
  validate_policy
  merge_and_validate
  # --selftest 只读通过后返回 0；正式模式进入联网检查。
  if [[ "$SELFTEST" == "1" ]]; then run_selftest; return 0; fi
  run_checks
}
# main：入口；把 run 放在顶层执行，保证 die 的 exit 与 EXIT trap 按预期生效。
main() {
  run "$@"
}
main "$@"
```

条件：见卡头前提；`--selftest` 不要求边缘可达，但仍要求 `CSKF_UA_TOKEN` 格式合法且 `cdn-origin.json` 通过策略校验；正式模式要求 `<EDGE_IP>:443` 可达、证书链受 `CURL_CA_BUNDLE` 或系统信任、边缘按归一化策略返回预期状态。

检测/噪声：`--selftest` 无网络行为，仅 `stdout` 摘要与 `stderr` 日志；正式模式只产生 2 次 TLS 握手与 5 个只读 HTTP 探测请求（1 个允许、2 个 WAF 负例、1 个未登记 Host、1 个源站主机经边缘），不会写 hosts/DNS、不修改 CDN 配置、不执行响应体。

## 预期行为与失败分支

| 情况 | 自检脚本行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法到 `stdout`，不读配置、不联网 | 0 | `E_OK` |
| `--selftest` 且配置/令牌合法 | 校验 JSON 语法、策略字段、占位符与令牌格式；`stdout` 输出 `selftest ok: ... no_network=1`，不调用 OpenSSL/curl | 0 | `E_OK`（`policy.validated`/`config.loaded`/`selftest.ok`） |
| 正常靶场策略 | 叶证书 SAN 只含 `<FRONT_HOST>`、协议为 TLSv1.2/1.3；允许 Host 返回 200；路径外与无令牌请求返回 403/404；`<UNLISTED_HOST>` 返回 403/404/421；`<C2_ORIGIN_HOST>` 经边缘在 TLS/4xx 被拒绝 | 0 | `E_OK`（`tls.leaf_ok`/`http.allowed_ok`/`http.unlisted_rejected`/`http.origin_bypass_rejected`/`run.ok`） |
| 叶证书 SAN 含其他域名、通配符、只有 CN 无 SAN，或协商协议低于 TLSv1.2 | 证书/协议校验失败，停止后续探测 | 3 | `E_VERIFY`（`fatal`） |
| TLS 握手失败、边缘不可达或连接被重置（非证书名错误） | 握手阶段终止，不判断配置是否通过 | 2 | `E_NET`（`fatal`） |
| 允许探测返回 403/401 | 说明 WAF、UA 令牌、路径或 Host 配置不符；按 `http_status_class` 退出 | 4 | `E_AUTH`（`http.allowed_failed`） |
| 允许探测返回 404/409/413/421/429/5xx | 按 D02 第 5.2 节映射；`404` 为 `E_NOT_FOUND`，`421`/`409`/`413` 为校验类，`429` 为限流，`5xx` 为内部错误 | 1/3/2 | `E_NOT_FOUND`/`E_FRAG`/`E_FRAME`/`E_VERIFY`/`E_RATE_LIMIT`/`E_INTERNAL` |
| 路径移出 `<URI_PREFIX>` 或 UA 不含 `<UA_TOKEN>` 却返回 200/其他非 403/404 | WAF 负例失败，说明默认拒绝或允许规则未按最小集合落地 | 3 | `E_VERIFY`（`http.waf_path_failed`/`http.waf_ua_failed`） |
| `<UNLISTED_HOST>` 返回 200 | 边缘未拦截未登记 Host，停止 | 3 | `E_VERIFY`（`http.unlisted_failed`） |
| `<C2_ORIGIN_HOST>` 经边缘返回 2xx/3xx | 判定存在意外域前置路径，停止 | 3 | `E_VERIFY`（`http.origin_bypass_accepted`） |
| `<C2_ORIGIN_HOST>` 经边缘返回 5xx | 边缘或回源异常，按 `E_INTERNAL` 失败 | 2 | `E_INTERNAL`（`http.origin_bypass_error`） |
| `curl` 退出码 28 | 连接或响应超时 | 2 | `E_TIMEOUT`（`curl_rc_fail`/`fatal`） |
| `curl` 退出码 51/60 | 证书链或主机名校验失败（常见于测试 CA 未导入 `CURL_CA_BUNDLE` 或 SAN 不符） | 3 | `E_VERIFY`（`curl_rc_fail`/`fatal`） |
| 配置缺失或不可读 | 缺失按 `E_ARG`，存在但不可读按 `E_PERM`，不联网 | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 空文件、超 1 MiB、BOM、非纯 ASCII、语法错误、顶层非对象 | 文件/语法层拒绝，不进入策略校验 | 3 | `E_JSON`（`fatal`） |
| 策略字段不符：SAN 非单元素、`min_tls` 非 TLSv1.2/1.3、`cache.mode` 非 bypass、`waf.allow` 多于两条、`origin.tls_verify` 非 true、`access_log` 未启用、`allow_cidrs` 含 `0.0.0.0/0` 或 `::/0` | `jq` 策略校验失败，不联网 | 3 | `E_VERIFY`（`fatal`） |
| `CSKF_UA_TOKEN` 缺失、长度不在 16–256 或含非法字符；占位符格式非法 | 合并校验失败，不联网 | 1 | `E_ARG`（`fatal`） |

## 对应检测观测

以下观测点按库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 中 Host/SNI 不一致、域前置/重定向、证书与 TLS 字段及误报条件的既有条目整理，并衔接 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[域前置Host与SNI分离](../transport/域前置Host与SNI分离.md) 与 [Worker重定向与诱饵回退](Worker重定向与诱饵回退.md) 的检测口径。本卡只做文档核对，未在真实 CDN 账号采集边缘日志；具体规则名、字段路径与阈值**写卡时回填**。

- **边缘日志的 SNI/Host 不一致与 421**：自有 CDN 边缘访问日志中按同一请求关联 `sni` 与 `host`；出现 `sni=<FRONT_HOST>` 且 `host=<ALLOWED_HOST>` 属于已登记的受控组合，其他组合（尤其 `host=<UNLISTED_HOST>` 或 `sni=<C2_ORIGIN_HOST>`）应伴随 `status=403/404/421`。`421 Misdirected Request`（RFC 7540 第 9.1.2 节、RFC 9110 第 15.5.20 节）表示连接权威与请求主机不匹配，是 SNI/Host 不一致被拒绝的直接信号；若同一域名持续出现 421，检查是否有人把 `<C2_ORIGIN_HOST>` 或其他域名解析到该边缘并更改 `Host` 头。规则阈值按基线频率设定，**写卡时回填**。
- **WAF 403 与路径/UA 过滤噪声**：`waf.allow` 只有 `<URI_PREFIX>` 路径前缀与含 `<UA_TOKEN>` 的 UA 两条规则，未命中路径应返回 404、其他拒绝返回 403。边缘日志中 `status=403` 突增可能来自扫描器或 UA 不含令牌的正常客户端，也可能来自自检的负例；用 `ua_present`、`uri_path` 与探测来源 IP 区分。不要把 UA 令牌本身记入日志或告警正文；若需要关联令牌是否匹配，只记布尔值 `ua_present`。误报条件包括健康检查、证书续期探活与运维脚本使用不同 UA，应按来源与频率降噪。
- **回源 5xx 与源站 ACL 命中/拒绝**：源站只允许 CDN 回源网段，源站防火墙或反向代理日志中来自非回源网段的连接应被拒绝并记录；边缘侧出现 `origin_status=5xx` 时关联源站 4xx/5xx、TLS 握手失败与源站 ACL 拒绝记录，判断是回源 SNI/Host 不一致（如 `origin.sni` 与源站证书不匹配）、源站证书过期还是回源网段列表过期。正常回源连接应只来自 CDN 供应商官方网段，更新网段后需核对旧网段已移除。
- **证书 SAN 与 SNI 变化**：边缘证书轮换或配置错误会新增/移除 SAN，直接用 `openssl s_client -connect <EDGE_IP>:443 -servername <FRONT_HOST> -brief` 与 `-showcerts | openssl x509 -noout -ext subjectAltName` 复验；出现通配符 SAN、同时包含 `<FRONT_HOST>` 与 `<C2_ORIGIN_HOST>` 的多域名证书、或 SAN 不再覆盖 `<FRONT_HOST>` 时，前者的风险是其他域名的 SNI 也能通过主机名校验，后者会直接导致客户端证书校验失败。证书透明度日志或自有证书监控只针对自有测试域，不作为第三方侦察手段；自检输出只写 `san_count` 与协议，不落证书 DER。
- **直接访问边缘但 Host 为未登记域或源站域**：在边缘日志中按 `sni`/`host` 分组统计非常规组合，`sni=<FRONT_HOST>`、`host=<UNLISTED_HOST>` 连续出现通常意味着有人在探测允许清单；`sni=<C2_ORIGIN_HOST>`、`host=<ALLOWED_HOST>` 出现并被 TLS 拒绝或返回 4xx 说明“无意外域前置”的边界生效，若该组合返回 200/3xx 则表明边缘证书或路由允许了源站主机名，应视为高优先级配置缺陷。自检脚本 `http.unlisted_rejected`/`http.origin_bypass_rejected` 只为本地记录，检测以 CDN 边缘日志和源站日志为准。
- **客户端侧与网络侧关联**：隔离靶场的 `curl` 只发 `GET <URI_PREFIX>/probe`，用户代理为 `<UA_TOKEN>`（负例为固定测试 UA）；若同时启用 Zeek，可用 `ssl.log` 的 `server_name` 与 `http.log` 的 `host` 通过 `uid` 关联，核对 `x509.log` 中证书 SAN/subject 与 `<FRONT_HOST>`；靶场结束后删除 `.log` 副本。公网生产检测应结合企业出口日志中同一 TLS 连接内 SNI 与 HTTP Host 的长期不一致、目标为自有域还是外部域、证书签发者与 SAN 范围综合判断，不能仅凭单次不一致告警。
- **ATT&CK 回填**：`T1090.004`（Proxy: Domain Fronting，<https://attack.mitre.org/techniques/T1090.004/>）对应借 CDN 边缘与 Host/SNI 分离隐藏真实源站的行为；`T1573.002`（Encrypted Channel: Asymmetric Cryptography，<https://attack.mitre.org/techniques/T1573.002/>）对应 TLS 握手中的非对称加密与证书使用；可关联 `T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071.001/>）。库内对应检测映射见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [域前置Host与SNI分离](../transport/域前置Host与SNI分离.md)；本卡未新增规则文件，规则名与阈值**写卡时回填**。

## 清理与回滚

- 自检临时产物：`selfcheck.sh` 的 `EXIT` trap 会删除 `mktemp -d` 创建的临时目录（含 `tls-brief.txt`、`chain.pem`、`san.txt`、`curlrc` 与各 `.body` 响应文件）；若进程被强制终止导致残留，只删除本次运行明确记录或可确认属于本次运行的临时目录，不批量删除其他 `/tmp` 内容。
- 恢复 CDN 测试配置：变更前导出或记录原有源站设置、证书、缓存规则、WAF 规则、回源网段与日志配置；测试结束按备份恢复或删除新增的测试源站/规则，撤销测试证书、删除测试 DNS 记录与 CNAME，确认 `<FRONT_HOST>` 不再指向测试边缘或恢复原解析。复验：`openssl s_client -connect <EDGE_IP>:443 -servername <FRONT_HOST> -brief` 与应用侧 `curl` 返回原状态，边缘日志不再出现本次测试的 `probe` 记录。
- 恢复源站 ACL 与监听：移除为测试临时放开的回源网段规则或安全组入站条目，恢复源站防火墙默认拒绝；关闭测试用源站监听（如回环 443 或隔离端口）；复验源站只接受 CDN 回源网段、非允许网段连接被拒绝且无额外监听端口。
- 令牌与凭据：在 CDN WAF 与源站轮换 `<UA_TOKEN>`，撤销测试令牌；在当前 shell 清除 `CSKF_UA_TOKEN`、`CSKF_CONFIG` 与各 `CSKF_*` 覆盖变量（Bash `unset CSKF_UA_TOKEN CSKF_CONFIG CSKF_FRONT_HOST CSKF_ALLOWED_HOST CSKF_UNLISTED_HOST CSKF_C2_ORIGIN_HOST CSKF_ALLOWED_ORIGIN_HOST CSKF_ORIGIN_SNI CSKF_EDGE_IP CSKF_URI_PREFIX CSKF_LOG_LEVEL`；PowerShell 用 `Remove-Item Env:CSKF_*` 逐项或按前缀清理）；删除未入库的临时配置、`stderr` 日志与令牌文件，确认仓库只保留本卡 Markdown。
- hosts/DNS 复验：脚本全程使用 `curl --resolve` 与 `openssl -connect`，不写系统 hosts、不改 DNS；复验 hosts 文件无本次实验条目（Windows `ipconfig /flushdns`、Linux `resolvectl flush-caches` 仅在确实手工改过解析时使用），并用 `curl --resolve` 之外的普通解析确认测试域名不指向 `<EDGE_IP>`（除非靶场本就如此）。
- 日志与采集副本：删除从 CDN 控制台导出的访问日志、源站日志与抓包副本；若临时启用了本机抓包或 Zeek，停止采集并删除 `.pcap`/`.log` 副本，检查任何导出文本已去掉完整 UA、Cookie 与 Authorization 后再决定是否保留。
- 回滚后复验：重新执行 `jq -e . cdn-origin.json >/dev/null && bash -n selfcheck.sh`；在恢复后的基线配置上运行 `CSKF_UA_TOKEN=<轮换后的测试令牌> bash selfcheck.sh --selftest` 应退出 0；新开 shell 运行 `env | grep '^CSKF_'` 应无输出。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元分段、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层注入、JSON Lines 字段、退出码 0–4、依赖基线与第 7 节代码卡分段约定。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-102 需求行、占位符与检测观测清单。
- [代码卡 README](../README.md)：同目录代码卡目录与约定（本次按限制只写本卡文件，未改 README 与交接清单）。
- [Worker重定向与诱饵回退](Worker重定向与诱饵回退.md)（R-C2X-100）、[域前置Host与SNI分离](../transport/域前置Host与SNI分离.md)（R-C2X-66）、[nginx与iptables规则](../redirector/nginx与iptables规则.md)：同主题边缘过滤、SNI/Host 分离客户端与自建重定向器对照，未复制其源码或正文。
- [协议与帧格式约定](../协议与帧格式约定.md)（D03）、[server/API契约](../server/API契约.md)（D04）、[自签测试CA与校验](../transport/自签测试CA与校验.md)：源站鉴权与会话边界、测试 CA 与证书校验口径。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)：SNI/Host 不一致、域前置、证书、WAF 与回源日志的检测观测与误报条件。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 / 核对内容 | 许可 / 说明 |
| --- | --- | --- | --- | --- |
| OpenSSL `s_client` 手册页 | OpenSSL Project | <https://docs.openssl.org/master/man1/openssl-s_client/> | OpenSSL 3.5 LTS（3.2+ 基线）；`-connect`、`-servername`、`-brief`、`-showcerts`、`-ext subjectAltName` | Apache-2.0（OpenSSL 3.x） |
| OpenSSL `x509` 手册页 | OpenSSL Project | <https://docs.openssl.org/master/man1/openssl-x509/> | `-noout -ext subjectAltName` 输出 SAN 扩展 | Apache-2.0 |
| curl 手册页 | curl Project | <https://curl.se/docs/manpage.html> | curl 8.24.0（8.x 基线）；`--resolve`、`-H`、`--max-time`、`-o`、`-w`、`-A`、`--config`、退出码 28/51/60 | curl 许可（MIT/X 衍生，见上游 COPYING） |
| jq 手册与下载页 | jq Project | <https://jqlang.github.io/jq/manual/>、<https://github.com/jqlang/jq/releases> | jq 1.7+（核对时 1.8.2）；`jq -e`、`getpath`、`all`、`index`、`split`、`test` | MIT（上游 LICENSE） |
| RFC 6066：TLS Extensions（SNI） | IETF | <https://www.rfc-editor.org/rfc/rfc6066> | Server Name Indication 扩展与主机名语义 | IETF Trust 文档许可 |
| RFC 9110：HTTP Semantics | IETF | <https://www.rfc-editor.org/rfc/rfc9110> | Host 头语义、421 Misdirected Request（第 15.5.20 节）与 403/404 语义 | IETF Trust 文档许可 |
| RFC 7540：HTTP/2 | IETF | <https://www.rfc-editor.org/rfc/rfc7540> | 421 Misdirected Request（第 9.1.2 节） | IETF Trust 文档许可 |
| RFC 8446：TLS 1.3 | IETF | <https://www.rfc-editor.org/rfc/rfc8446> | TLS 1.3 握手与证书语义 | IETF Trust 文档许可 |
| RFC 2606：Reserved Top Level DNS Names | IETF | <https://www.rfc-editor.org/rfc/rfc2606> | `.test` 保留测试域名 | IETF Trust 文档许可 |
| MITRE ATT&CK：T1090.004、T1573.002、T1071.001 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1090.004/>、<https://attack.mitre.org/techniques/T1573.002/>、<https://attack.mitre.org/techniques/T1071.001/> | Proxy: Domain Fronting；Encrypted Channel: Asymmetric Cryptography；Application Layer Protocol: Web Protocols | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 `cdn-origin.json` 策略示例及 `selfcheck.sh` 脚本为项目原创内容，采用 MIT 许可（项目补写），取得日期 2026-12-23。文中引用的 OpenSSL、curl、jq、IETF RFC、MITRE ATT&CK 名称与 URL 归各自发布方所有，仅作出处标注；第三方组件的使用与分发遵守其原许可。示例域名（`.test` 保留名）、回环地址、时间戳、状态码、字节数与回源 CIDR 均为隔离靶场占位值；文中不包含真实 CDN 地址、公网 IP、真实令牌、凭据、密钥或真实恶意代码。证据状态为 `文档核对`，未在真实 CDN 账号部署或采集实机日志。




