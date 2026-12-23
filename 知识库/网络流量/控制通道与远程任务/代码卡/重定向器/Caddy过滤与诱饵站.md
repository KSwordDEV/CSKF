# Caddyfile 反向代理过滤与诱饵站配置（R-C2X-99）
语言/运行时：Caddyfile 配置（Caddy 2.7+ HTTP 服务器）+ Bash/Python 3.11+ 靶场辅助脚本 ｜ 平台与架构：Linux x86_64（Windows 10/11 x64 可运行 Caddy，但 443 绑定与文件权限按对应平台换算） ｜ 依赖与版本：Caddy 2.7+（D02 第 8 节基线 2.8+，2026-12-22 核对官方 2.11.9）、OpenSSL 3.5 LTS、Python 3.11+、jq 1.7+、curl 8.x ｜ 前提与权限：仅已授权隔离靶场；自有域名与自签/自有 CA 测试证书，443 端口可达且绑定需 Linux root 或 `CAP_NET_BIND_SERVICE`，`<ACCESS_LOG>` 父目录对 Caddy 进程可写 ｜ 动作：`:443` 站点 `tls <CERT_PEM> <KEY_PEM>` → 命名匹配器 `@allowed` 同时约束 `header User-Agent "*<UA_TOKEN>*"`、`path /<URI_PREFIX>/*`、`expression {http.request.tls.server_name} == "<ALLOWED_SNI>"` → 有序 `route @allowed { reverse_proxy <C2_UPSTREAM> }` → 兜底 `route { root * <DECOY_ROOT>; rewrite * /decoy.html; file_server }` → `log { output file <ACCESS_LOG>; format json }`；`caddy validate --config <CADDYFILE> --adapter caddyfile` 与 `caddy fmt --diff <CADDYFILE>` 校验 ｜ 占位符：`<CERT_PEM>`、`<KEY_PEM>`、`<ALLOWED_SNI>`、`<UA_TOKEN>`、`<URI_PREFIX>`、`<C2_UPSTREAM>`、`<DECOY_ROOT>`、`<ACCESS_LOG>`、`<CADDYFILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-99 的 Caddyfile 配置与靶场辅助脚本，面向防守方与学习者，在**已授权隔离靶场**说明「TLS SNI + HTTP User-Agent + URI 前缀三条件联合过滤，命中才反向代理，未命中统一返回静态诱饵页」的工作方式、复现条件与检测观测。Caddy 在 443 端口终止 TLS，能读取 ClientHello 的 SNI 与 HTTP 明文头/路径，因此比四层 SNI 预读能检查更多条件；后再用 `reverse_proxy` 把命中的请求转发到靶场自建上游测试服务，其余请求由静态文件服务返回同一份 `<DECOY_ROOT>/decoy.html`。

全部示例只使用本机回环地址（`127.0.0.1`）、`.test` 保留域名、自建测试服务、自签测试证书与 `<...>` 占位符；不写真实域名、公网 IP、密钥、令牌或外部服务地址。后端协议遵循 [协议与帧格式约定](../协议与帧格式约定.md)（D03）与 [server/API契约](../server/API契约.md)（D04）：HTTPS 下的 `<URI_PREFIX>/register`、`<URI_PREFIX>/poll`、`<URI_PREFIX>/result`、`<URI_PREFIX>/healthz` 使用 D04 的状态码与错误短码；本卡只配置入口过滤与转发，不解析业务信封，也不改动 D04 服务端。

配置注入参考 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）的四层优先级与 `CSKF_*` 命名；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，写法按 [写作规范](../../../../../项目文档/写作规范.md)。检测字段衔接 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.4、2.5、3.4、6 节与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。本卡为静态撰写与文档核对，**未在本机运行 Caddy、未采集实机访问日志或抓包**，证据状态为 `文档核对`。

### 上游契约衔接与教学观测目标

重定向器不解析 D03 信封或 D04 鉴权，只把命中 `@allowed` 的字节流原样交给 `<C2_UPSTREAM>`。D04 的 `<URI_PREFIX>/register`、`<URI_PREFIX>/poll`、`<URI_PREFIX>/result` 与 `<URI_PREFIX>/healthz` 在 Caddy 侧与普通路径无差别，都只经过 `path /<URI_PREFIX>/*` 前缀判定；响应状态码由上游决定，`200`/`204` 与 `400`/`401`/`404`/`409`/`413`/`429`/`503` 按 D02 第 5.2 节与 D04 的 `error` 信封语义返回，错误短码由 D03/D04 定义而**不由** Caddy 生成。Caddy 自身只在 `reverse_proxy` 无法连接上游时返回 `502`，该状态码不在 D02 第 5.2 节短码映射内，防守侧应把它视为「重定向器到上游链路故障」的独立信号。

教学观测目标有三项：一是理解 SNI（TLS 层）、`User-Agent` 与 `path`（HTTP 层）分属不同协议层，只有终止 TLS 的反向代理才能同时约束三者；二是理解有序 `route` 与兜底 `rewrite` 如何使未命中请求在状态码和响应大小上收敛为同一诱饵页，以及 `request.uri` 被改写对日志判读的影响；三是按 `request.tls.server_name`、`request.host`、`request.uri`、`user_agent`、`status`、`size` 六字段建立「允许进入反代 / 诱饵回退 / 上游故障」三类分类，并识别误报条件。上述目标对应 T1090.004 与 T1071.001 的流量侧观测，不提供绕过公共 CDN、隐藏对第三方攻击来源或部署真实 C2 的步骤。

### 调用链关键约定与易错点

1. **`:443` 站点地址不按 Host 过滤**：`:443` 是仅含端口的站点地址，匹配所有到达 443 端口的请求，不限制 `Host` 头。准入判断完全由 `@allowed` 承担，不能误以为 `:443` 自带域名白名单；若客户端把 `Host` 改成任意值但 SNI、UA、路径三项都满足，仍会被反代到 `<C2_UPSTREAM>`（这正是检测观测中需同时比较 `request.tls.server_name` 与 `request.host` 的原因）。
2. **`tls <CERT_PEM> <KEY_PEM>` 的语义与权限**：显式给出 PEM 证书与私钥路径时，Caddy 不对该站点执行自动 HTTPS 的 ACME 申领；配合全局 `auto_https off` 可避免靶场环境向外部发起证书申请。`<CERT_PEM>` 的 SAN 应包含 `<ALLOWED_SNI>` 以便客户端校验，`<KEY_PEM>` 权限设为 `0600` 且仅当前服务用户可读，不提交入库、不写日志。`caddy validate` 会因证书或私钥缺失、PEM 格式错误、密钥与证书不匹配直接失败，因此运行时先生成测试证书再校验。
3. **`@allowed` 内三条匹配器是「与」而非「或」**：Caddy 命名匹配器块中不同匹配器行按逻辑与合并，同一行内的多个参数才是逻辑或。`header User-Agent "*<UA_TOKEN>*"`、`path /<URI_PREFIX>/*` 与 `expression` 三项必须同时成立才放行；任意一项缺失或不等即整体不匹配，落入兜底诱饵。缺 UA、路径不在前缀下、SNI 缺失或不等的探测请求均得到同一诱饵页，不返回 403/404 差异响应。
4. **`header` 通配符与大小写**：`header User-Agent "*<UA_TOKEN>*"` 以 `*` 包裹值，按 Caddy 的 glob 子串匹配覆盖带前后缀的客户端 UA；`<UA_TOKEN>` 应是靶场固定标记，不含真实凭据，且由于 Caddy JSON 访问日志会记录 `user_agent`，该标记会出现在日志中，归档前按脱敏要求处理。头字段名 `User-Agent` 匹配不区分大小写，值的大小写敏感性以目标 Caddy 2.7+ 版本的 `MatchHeader` 实现为准；不要把 `<UA_TOKEN>` 写成含正则元字符的复杂串。
5. **`path` 匹配边界与查询串**：`path /<URI_PREFIX>/*` 作用于规范化后的 URL 路径，查询串不参与匹配；要求以 `/<URI_PREFIX>/` 开头，因此 `/<URI_PREFIX>` 本身与 `/<URI_PREFIX>other` 都不命中。通配符是否跨 `/` 匹配多级子路径由目标版本的 `path`/glob 实现决定，靶场按实际版本核对；`<URI_PREFIX>` 不带前导 `/`，避免拼出 `//`。路径匹配为精确大小写敏感，大小写变更的探测会落诱饵。
6. **`expression` 取 SNI 与无 SNI 分支**：`expression {http.request.tls.server_name} == "<ALLOWED_SNI>"` 使用 CEL 表达式，占位符在求值时替换为 TLS ClientHello 的 `server_name` 字符串。明文 HTTP/1.1、省略 SNI 的 TLS 客户端、以及启用 ECH（Encrypted Client Hello）隐藏 SNI 的连接，其 SNI 为空或不等于 `<ALLOWED_SNI>`，表达式为假并落诱饵；因此「443 上收到请求但访问日志无 SNI」本身既是失败分支，也是可观测的探测特征。表达式为严格字符串相等，大小写敏感，`<ALLOWED_SNI>` 须与证书 SAN 中的 DNS 名一致。
7. **有序 `route` 与 Caddy 指令排序**：Caddy 默认按固定优先级重排同层级指令，`route` 则严格保留其内部指令与多个 `route` 的出现顺序。本卡先写 `route @allowed { reverse_proxy <C2_UPSTREAM> }`，再写无匹配器的 `route { ... }`：命中 `@allowed` 的请求由第一个 `route` 处理并终止，不会继续进入兜底；未命中的请求跳过第一个 `route`，由第二个 `route` 提供诱饵页。若把两个 `route` 顺序颠倒，兜底 `route` 会先匹配所有请求，合法请求也永远到不了上游。
8. **`reverse_proxy` 的默认头与上游失败**：`reverse_proxy <C2_UPSTREAM>` 默认把请求 URI（含查询串）原样转发，保留客户端 `Host` 头，并补充 `X-Forwarded-For`、`X-Forwarded-Host`、`X-Forwarded-Proto`；`<C2_UPSTREAM>` 写 `host:port` 或 `http(s)://host:port`，靶场指向回环自建测试服务。**上游不可达时 Caddy 返回 502，不会自动落入后续诱饵 `route`**；合法三条件请求出现 `status=502` 说明上游故障或被探测触发，而不是「过滤失败」。
9. **兜底 `rewrite * /decoy.html` 的日志后果**：`rewrite` 是内部路径改写，不向客户端发 3xx 重定向；`<DECOY_ROOT>/decoy.html` 必须存在且可读，否则 `file_server` 返回 404/403，破坏「未命中统一返回同一诱饵页」的性质。访问日志中的 `request.uri` 在 `rewrite` 后通常记为 `/decoy.html`（可能保留查询串），因此不能仅按原始探测路径关联日志；判读应结合 `request.tls.server_name`、`user_agent`、`status` 与 `size`。
10. **日志字段与脱敏**：`log { output file <ACCESS_LOG> format json }` 输出 Caddy 原生结构化 JSON Lines（每行一个对象），本卡关注 `request.tls.server_name`、`request.host`、`request.uri`、`user_agent`、`status`、`size`。该格式**不是** D02 第 4 节自产日志的 `ts`/`level`/`component`/`event`/`rc` 字段集；Caddy 默认还可能记录 `request.headers`、`resp_headers` 与 `duration_ms`，靶场请求禁止携带真实 `Authorization`/`Cookie`，日志归档前按 D02 第 4.3 节脱敏 `<UA_TOKEN>` 与客户端标识，且日志文件不提交入库。
11. **`route` 与 `handle` 的差异**：Caddy 的 `handle` 也是按出现顺序执行且命中后终止，但 `handle` 内指令仍按 Caddy 默认指令排序；`route` 则连内部指令顺序也一并保留。本卡两段都是单一职责（一段只有 `reverse_proxy`，一段是 `root`→`rewrite`→`file_server` 的严格先后链），用 `route` 明确表达「先过滤反代、后静态诱饵」的依赖顺序，避免 `rewrite` 与 `file_server` 被默认排序打乱。若改用 `handle`，必须为 `root`/`rewrite`/`file_server` 另加嵌套 `route` 或验证排序结果。
12. **占位符渲染与 Caddy 原生环境变量替换**：Caddyfile 语法支持 `{$ENV_VAR}` 形式的运行时环境变量替换，但清单行要求配置中明确出现 `tls <CERT_PEM> <KEY_PEM>`、`header User-Agent "*<UA_TOKEN>*"` 等字面占位符，因此本卡采用「模板 `<CADDYFILE>.in` + 辅助脚本替换」的静态渲染方式，不把 `CSKF_*` 直接写进 Caddyfile；这样 `caddy validate` 校验的就是最终生效文本，便于审计与差异比对。若迁移到 `{$CSKF_*}` 运行时替换，须另行处理缺失变量的默认值与 `caddy validate` 时的环境变量注入，且不再通过 `<CADDYFILE>` 文本体现占位符。
13. **`caddy fmt --diff` 与 `caddy validate` 的分工**：`caddy fmt --diff <CADDYFILE>` 只检查排版差异（缩进、空行与指令规范化），不解析 TLS 证书也不检查上游可达性；`caddy validate --config <CADDYFILE> --adapter caddyfile` 会按 Caddyfile 适配器构建完整运行配置并加载证书/私钥，但不绑定端口、不处理请求。两者均通过只说明「配置可被 Caddy 解析」，不代表 443 已成功监听或 `<DECOY_ROOT>/decoy.html` 已存在；启动后仍需按下方自检矩阵核对实际响应。
14. **与同主题四层/七层方案的边界**：[nginx与iptables规则](../redirector/nginx与iptables规则.md) 同时给出 nginx 七层过滤与 iptables 四层 DNAT；本卡仅覆盖 Caddy 的七层终止 TLS 方案。Caddy 的优势是 Caddyfile 表达三条件匹配与静态诱饵紧凑、原生 JSON 访问日志便于按字段查询；代价是重定向器持有 `<KEY_PEM>` 并接触明文，且未在 `log` 中配置 `roll`，长时间运行须自行处理日志轮转与权限。需要四层 TLS 透传（不终止 TLS、只按 SNI 分流）时改用 `stream ssl_preread` 类配置，不要把两种方案叠在同一 443 端口。

## 配置、占位符与日志

九个占位符均来自清单行，按 D02 第 2.1 节四层注入口径（命令行 > `CSKF_*` 环境变量 > JSON 配置文件 > 编译/脚本默认）在辅助脚本中合并；`<CERT_PEM>`、`<KEY_PEM>` 与 D02 第 2.3 节 `<TLS_CERT>`、`<TLS_KEY>` 语义一致，`<ACCESS_LOG>` 对应 D02 `<LOG_FILE>` 的路径角色但采用 Caddy 原生 JSON 字段。Caddyfile 模板本身保留 `<...>` 字面占位符，由 `caddy-lab-setup.sh` 渲染替换后再交给 Caddy；下表默认值仅限回环与 `.test` 保留域名。

| 占位符 | 类型与靶场默认值 | JSON 字段 | 环境变量 | 本卡用途与约束 |
| --- | --- | --- | --- | --- |
| `<CERT_PEM>` | path，`./certs/lab.crt` | `cert_pem` | `CSKF_CERT_PEM` | `tls <CERT_PEM> <KEY_PEM>` 的 PEM 叶证书，SAN 含 `<ALLOWED_SNI>`；≤260 字符，不提交真实证书 |
| `<KEY_PEM>` | path，`./certs/lab.key` | `key_pem` | `CSKF_KEY_PEM` | `<CERT_PEM>` 对应 PEM 私钥，权限 `0600`；不提交、不写日志、不进抓包归档 |
| `<ALLOWED_SNI>` | host，`c2.lab.test` | `allowed_sni` | `CSKF_ALLOWED_SNI` | `expression` 严格比较的 TLS SNI，1–253 字符小写 FQDN `[a-z0-9.-]`，与证书 SAN 一致；靶场用 `.test` |
| `<UA_TOKEN>` | string，`cskf-lab-agent` | `ua_token` | `CSKF_UA_TOKEN` | `header User-Agent "*<UA_TOKEN>*"` 的子串标记，1–64 字符 `[A-Za-z0-9._~-]`，不含真实令牌 |
| `<URI_PREFIX>` | string，`api/v1` | `uri_prefix` | `CSKF_URI_PREFIX` | 拼入 `path /<URI_PREFIX>/*`，不带前导或尾随 `/`，仅 `[A-Za-z0-9._~-]`，1–128 字符 |
| `<C2_UPSTREAM>` | host[:port] 或 url，`127.0.0.1:8443` | `c2_upstream` | `CSKF_C2_UPSTREAM` | `reverse_proxy` 的上游地址；仅回环或隔离网段，不写公网 IP 与真实 C2 域名 |
| `<DECOY_ROOT>` | path，`./decoy` | `decoy_root` | `CSKF_DECOY_ROOT` | `root * <DECOY_ROOT>` 的静态目录，须含 `decoy.html`；≤260 字符，不得用 `..` 越出工作目录 |
| `<ACCESS_LOG>` | path，`./caddy-access.jsonl` | `access_log` | `CSKF_ACCESS_LOG` | `output file <ACCESS_LOG>` 的 Caddy JSON 访问日志；父目录需可写，单文件 ≤5 MB，日志不提交 |
| `<CADDYFILE>` | path，`./Caddyfile` | `caddyfile` | `CSKF_CADDYFILE` | 渲染后的配置入口；模板由下方 `<CADDYFILE>` 第 1–5 段拼合为 `<CADDYFILE>.in`，替换全部占位符后供 `caddy validate`/`caddy run` 读取 |

辅助脚本 `caddy-lab-setup.sh` 的子命令：`render`（按四层合并渲染 `<CADDYFILE>`）、`cert`（用 OpenSSL 3.5 LTS 生成靶场自签证书）、`validate`（执行格式与配置校验）、`logstats`（只读汇总 `<ACCESS_LOG>` 判读字段）；公共选项 `--config <path>`（默认 `./cskf.json`）、各字段同名小写长选项 `--cert-pem` 等与 `--help`。显式指定的 `--config` 不存在退出 1（`E_ARG`），JSON 语法错、BOM、非 UTF-8、顶层非对象退出 3（`E_JSON`），字段类型或取值不合规退出 1（`E_ARG`），文件读写被拒退出 4（`E_PERM`）。

隔离靶场 `cskf.json` 示例（合法 JSON，不含真实域名、凭据与私钥）：

```json
{
  "cert_pem": "./certs/lab.crt",
  "key_pem": "./certs/lab.key",
  "allowed_sni": "c2.lab.test",
  "ua_token": "cskf-lab-agent",
  "uri_prefix": "api/v1",
  "c2_upstream": "127.0.0.1:8443",
  "decoy_root": "./decoy",
  "access_log": "./caddy-access.jsonl",
  "caddyfile": "./Caddyfile"
}
```
条件：仅在隔离靶场临时目录使用；`<CERT_PEM>`/`<KEY_PEM>` 由 `cert` 子命令生成，读取配置本身不启动监听、不访问上游，测试后删除临时配置，不提交真实地址与证书。
检测/噪声：读取配置不产生网络行为；`render` 只写出 `<CADDYFILE>` 文本，不打印 `<KEY_PEM>` 内容或真实凭据，可用 `jq -e . cskf.json >/dev/null` 校验 JSON 合法性。

Caddy 原生 JSON 访问日志示例（虚构示意，时间戳、UA 与大小为示意值，不是实测输出；每行一个完整 JSON 对象）：

```jsonl
{"level":"info","ts":1798000000.123,"logger":"http.log.access","msg":"handled request","request":{"remote_ip":"127.0.0.1","remote_port":"54321","proto":"HTTP/2.0","method":"GET","host":"c2.lab.test","uri":"/api/v1/poll","path":"/api/v1/poll","headers":{"User-Agent":["cskf-lab-agent/1.0"],"Host":["c2.lab.test"]},"tls":{"server_name":"c2.lab.test","proto":"h2"}},"bytes_read":0,"user_agent":"cskf-lab-agent/1.0","status":200,"size":128,"duration_ms":0.8,"resp_headers":{"Content-Type":["application/json"]}}
{"level":"info","ts":1798000001.456,"logger":"http.log.access","msg":"handled request","request":{"remote_ip":"127.0.0.1","remote_port":"54322","proto":"HTTP/1.1","method":"GET","host":"c2.lab.test","uri":"/decoy.html","path":"/decoy.html","headers":{"User-Agent":["curl/8.24.0"],"Host":["c2.lab.test"]},"tls":{"server_name":"c2.lab.test","proto":"http/1.1"}},"bytes_read":0,"user_agent":"curl/8.24.0","status":200,"size":2048,"duration_ms":0.3,"resp_headers":{"Content-Type":["text/html; charset=utf-8"]}}
{"level":"info","ts":1798000002.789,"logger":"http.log.access","msg":"handled request","request":{"remote_ip":"127.0.0.1","remote_port":"54323","proto":"HTTP/1.1","method":"GET","host":"c2.lab.test","uri":"/decoy.html","path":"/decoy.html","headers":{"User-Agent":["cskf-lab-agent/1.0"],"Host":["c2.lab.test"]},"tls":{"server_name":"wrong.lab.test","proto":"http/1.1"}},"bytes_read":0,"user_agent":"cskf-lab-agent/1.0","status":200,"size":2048,"duration_ms":0.3,"resp_headers":{"Content-Type":["text/html; charset=utf-8"]}}
```
条件：仅在已授权隔离靶场运行 Caddy 并产生访问日志后读取；`<ACCESS_LOG>` 由调用方重定向或复制到仅当前用户可读写的受控文件，用完删除，不提交入库；可用 `jq -c .` 逐行校验。
检测/噪声：日志为 Caddy 原生访问记录，不是系统遥测；示例三行分别对应「三条件同时满足进入反代」「UA 不符落诱饵」「SNI 不符落诱饵」。字段 `user_agent` 含 `<UA_TOKEN>` 原文、`request.headers` 可能含敏感头，归档前按 D02 第 4.3 节脱敏；`request.uri` 在 `rewrite` 后通常显示为 `/decoy.html`。

| 退出码 | 短码 | 触发场景（辅助脚本与 Caddy 校验统一映射） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`render` 渲染成功且无残留 `<...>` 占位符；`cert` 生成并核对 SAN；`validate` 的 `caddy fmt --diff` 无差异且 `caddy validate` 返回 0；`logstats` 只读汇总成功 |
| 1 | `E_ARG` | 未知子命令或参数缺值；九个占位符格式/取值越界（`<ALLOWED_SNI>` 非 FQDN、`<URI_PREFIX>` 含 `/`、`c2_upstream` 指向公网、`DECOY_ROOT` 含 `..`）；显式 `--config` 不存在；`<CADDYFILE>.in` 模板缺失或仍含未替换占位符；`<DECOY_ROOT>/decoy.html` 缺失（`validate`/`render` 前置检查） |
| 2 | `E_NET` / `E_INTERNAL` | 443 端口已被占用、上游 `<C2_UPSTREAM>` 不可达导致 Caddy 返回 502、或 `caddy run` 进程异常退出（`E_INTERNAL`）；`caddy validate` 自身失败统一按权限/校验分支归类，见下两行 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错、BOM、非 UTF-8、顶层非对象、重复键（`E_JSON`）；`caddy validate --config <CADDYFILE> --adapter caddyfile` 返回非 0（Caddy 自身退出码 1，脚本映射为 3）、`<CERT_PEM>` 与 `<KEY_PEM>` 不匹配或证书解析失败、`caddy fmt --diff` 非空表示格式未规范化、`jq` 解析 `<ACCESS_LOG>` 失败（`E_VERIFY`） |
| 4 | `E_PERM` | 绑定 443 缺少 root/`CAP_NET_BIND_SERVICE`；`<CERT_PEM>`/`<KEY_PEM>`/`<ACCESS_LOG>`/`<CADDYFILE>` 读写被拒；`<KEY_PEM>` 权限非 `0600`；`cert` 拒绝覆盖已有私钥且未传 `--force` |

### 配置注入、启动顺序与判读口径

- **四层注入落到何处**：`<CADDYFILE>` 模板由 Caddyfile 第 1–5 段拼成 `<CADDYFILE>.in`，九个占位符在 `render` 时按 `命令行 --<field> > CSKF_<NAME> > cskf.json 字段 > 脚本默认值` 合并后逐字替换；`cskf.json` 与 `CSKF_*` 只承载取值，不进入 Caddyfile 文本。因此 `caddy validate` 与 `caddy run` 读取的是同一份确定配置，不依赖运行时环境变量是否存在。
- **最小启动顺序**：`mkdir -p "$(dirname "$VAL_DECOY_ROOT")"` 并写入 `decoy.html` → `bash caddy-lab-setup.sh cert --config cskf.json` → `bash caddy-lab-setup.sh render --config cskf.json` → `bash caddy-lab-setup.sh validate --config cskf.json` → `caddy run --config <CADDYFILE> --adapter caddyfile` → `bash caddy-lab-probe.sh` → `bash caddy-lab-setup.sh logstats --config cskf.json`。任一步失败即停止后续步骤；`validate` 通过不代表 443 已绑定，需以 `caddy run` 输出与回环探测复验。
- **六字段判读顺序**：先按 `request.tls.server_name` 区分 `<ALLOWED_SNI>`、其他 SNI 与无 SNI；再按 `user_agent` 是否含 `<UA_TOKEN>`、`request.uri` 是否以 `/<URI_PREFIX>/` 开头区分三条件是否齐备；最后用 `status` 与 `size` 区分「上游响应」「上游 502」「诱饵页」。由于 `rewrite * /decoy.html` 会抹去原始路径，日志中的 `request.uri` 对诱饵分支不再等价于客户端请求行，判读时不要把 `/decoy.html` 当作独立业务路径。
- **日志字段与 D02 的关系**：Caddy 原生 JSON 日志的 `ts` 为 Unix 秒浮点而非 D02 第 4.1 节的 RFC 3339 UTC 毫秒字符串，且无 `level`/`component`/`event`/`session_id`/`task_id`/`rc` 字段；本卡按 Caddy 原生字段判读，不强行套用 D02 自产日志字段表。`user_agent` 与 `request.headers` 可能含 `<UA_TOKEN>` 与客户端敏感头，归档前按 D02 第 4.3 节脱敏或只投影六个关注字段。
- **离线性与权限边界**：`cert` 与 `render` 纯本机文件操作，不发起 DNS 或 TLS 连接；`validate` 读取证书但不监听端口；只有 `caddy run` 与 `caddy-lab-probe.sh` 产生回环网络行为。若靶场无 root，可把 `:443` 换成回环高端口做同结构对照，但此时 `expression` 中的 SNI 仍由 TLS ClientHello 提供，需配合 `curl --resolve <ALLOWED_SNI>:<port>:127.0.0.1` 核对；生产及清单行要求的 443 路径仍按卡头前提授权执行。

### 自检命令与预期判读对照

下表列出离线靶场逐层自检命令（均为单行调用，不写参数全集；`--resolve` 把 `<ALLOWED_SNI>` 固定解析到 `127.0.0.1`，`-k` 仅用于靶场自签证书）。各命令只连本机回环，不依赖公网 DNS 或外部服务；预期结果按「三条件齐备进反代、其余落诱饵」核对，`size` 的绝对值取决于上游与 `decoy.html` 内容，不写死数值。

| 阶段 | 单行命令 | 预期与失败含义 |
| --- | --- | --- |
| JSON 配置 | `jq -e . cskf.json >/dev/null` | 退出 0 表示合法 JSON；非 0 按 `E_JSON` 修配置 |
| 证书生成 | `bash caddy-lab-setup.sh cert --config cskf.json` | 输出 `subject=CN = <ALLOWED_SNI>` 与 `DNS:<ALLOWED_SNI>`；`<KEY_PEM>` 权限 `0600` |
| 配置渲染 | `bash caddy-lab-setup.sh render --config cskf.json` | 输出 `E_OK: rendered <CADDYFILE>`；残留 `<...>` 则退 1 |
| 格式与配置校验 | `caddy fmt --diff <CADDYFILE> && caddy validate --config <CADDYFILE> --adapter caddyfile` | 无差异且 `validate` 退出 0；证书/私钥不匹配或语法错误退 3 |
| 回环命中 | `curl -sS -k --resolve <ALLOWED_SNI>:443:127.0.0.1 -A 'x-<UA_TOKEN>-y' -o /dev/null -w '%{http_code} %{size_download}\n' https://<ALLOWED_SNI>/<URI_PREFIX>/poll` | 返回上游状态码与随上游变化的 `size`；`502` 表示上游不可达 |
| 回环诱饵 | `curl -sS -k --resolve <ALLOWED_SNI>:443:127.0.0.1 -A 'other-agent' -o /dev/null -w '%{http_code} %{size_download}\n' https://<ALLOWED_SNI>/<URI_PREFIX>/poll` | 返回 `200` 与 `<DECOY_ROOT>/decoy.html` 固定大小；404 表示诱饵文件缺失 |
| 日志汇总 | `bash caddy-lab-setup.sh logstats --config cskf.json` | 输出 `total`/`policy_hit`/`fallback`/`upstream_502`/`sni_mismatch`/`sizes`；`sizes` 双峰对应反代与诱饵 |
| 清理复验 | `bash caddy-lab-setup.sh cleanup --config cskf.json` | 输出 `E_OK: 443 not listening`；若 `WARN` 则人工核对原服务或残留进程 |

判读时先核对 `policy_hit` 与 `fallback` 是否和自检矩阵的请求数一致，再看 `sizes` 是否出现两个稳定簇；只有「命中簇的 UA/SNI/路径三条件齐备」且「诱饵簇收敛到同一大小」时，才能说明过滤与诱饵回退同时生效。

### 环境变量注入与不入库约束

辅助脚本按 D02 第 2.1 节读取 `CSKF_*` 环境变量，变量名由 JSON 字段大写加前缀构成，例如 `CSKF_ALLOWED_SNI`、`CSKF_UA_TOKEN`、`CSKF_URI_PREFIX`、`CSKF_C2_UPSTREAM`、`CSKF_DECOY_ROOT`、`CSKF_ACCESS_LOG`、`CSKF_CADDYFILE`、`CSKF_CERT_PEM`、`CSKF_KEY_PEM`。靶场临时会话可在当前 shell 中显式设置这些变量覆盖 `cskf.json`，不写入用户级或系统级环境变量；`<UA_TOKEN>` 是靶场过滤标记而非真实认证凭据，仍按 D02 第 4.3 节对待，避免在日志归档与截图中扩散。

文件落盘要求：`<KEY_PEM>` 由 `cert` 子命令设为 `0600` 且所在目录 `0700`；`<ACCESS_LOG>` 与其父目录仅当前用户可读写，不提交入库；`<CADDYFILE>` 与 `<CADDYFILE>.in` 只含占位符路径与回环地址，不写真实域名、私钥内容或外部服务地址。若需要在多份靶场配置间切换，用不同 `--config` 文件分别保存各自的 `cskf.json`，不要在同一 `<CADDYFILE>` 上叠加多组 `@allowed` 条件，以免破坏「三条件联合准入」的可读性与判读基线。

构建：`bash caddy-lab-setup.sh render --config cskf.json`（将 `<CADDYFILE>` 第 1–5 段拼合模板 `<CADDYFILE>.in` 渲染为 `<CADDYFILE>`；依赖 Bash、Python 3.11+、OpenSSL 3.5 LTS；证书、私钥、配置与日志不提交）。

校验：`caddy fmt --diff <CADDYFILE> && caddy validate --config <CADDYFILE> --adapter caddyfile`（Caddy 2.7+；`--diff` 无输出且 `validate` 退出 0 表示格式与配置有效，不发网络请求、不启动监听）。

## 代码单元

下方按职责分为 13 段：`<CADDYFILE>` 第 1–5 段按序拼合即完整 Caddyfile 模板 `<CADDYFILE>.in`（替换全部九个占位符后即为可被 `caddy validate` 直接校验的配置）；`caddy-lab-setup.sh` 第 1–6 段按序拼合即独立辅助脚本；`decoy.html` 为 `<DECOY_ROOT>` 下的统一诱饵页；`caddy-lab-probe.sh` 为离线回环三条件自检矩阵。每段依次给出解析、代码块与 `条件：`/`检测/噪声：` 两行，Caddyfile、HTML 与 Shell 注释均解释指令语义、输入来源、分支与失败走向。

### 1. Caddyfile：全局选项、`:443` 站点与 TLS 证书绑定

本段先关闭 Caddy 默认管理 API 与自动 HTTPS 申领，再声明 `:443` 站点并用 `tls <CERT_PEM> <KEY_PEM>` 绑定靶场证书与私钥。`:443` 不限定 Host，因此三段准入条件必须在下一节明确给出，否则所有 443 请求都会落到兜底诱饵。

```caddyfile
# <CADDYFILE> 第 1/5 段：全局选项、:443 站点地址与 tls 证书绑定
# 全局选项块必须位于 Caddyfile 顶部；admin off 关闭默认 :2019 管理端点，
# 避免隔离靶场多实例互相占用或外部访问管理 API 改动运行态配置。
{
	admin off
	# 显式提供 <CERT_PEM>/<KEY_PEM> 时不需要 ACME；auto_https off 阻止 Caddy
	# 对任何其他站点地址向外部 CA 发起自动证书申请，保持离线靶场边界。
	auto_https off
}

# :443 是仅含端口的站点地址：接收所有目的端口为 443 的 HTTP/HTTPS 请求，
# 不按 Host 过滤；Host 与 SNI/UA/路径的对应关系由 @allowed 与访问日志核对。
:443 {
	# tls <CERT_PEM> <KEY_PEM> 加载靶场 PEM 叶证书与私钥；Caddy 2.7+ 默认
	# 启用 TLS 1.2/1.3。<CERT_PEM> 的 SAN 应包含 <ALLOWED_SNI> 供客户端校验，
	# <KEY_PEM> 须为 0600 且仅 Caddy 服务用户可读，不提交入库、不写日志。
	# 证书缺失、PEM 损坏或密钥与证书不匹配会使 caddy validate 直接失败。
	tls <CERT_PEM> <KEY_PEM>
```
条件：见卡头前提；443 端口绑定需 root 或 `CAP_NET_BIND_SERVICE`，`<CERT_PEM>`/`<KEY_PEM>` 须由 `cert` 子命令预先生成且密钥权限为 `0600`。
检测/噪声：HTTPS 握手提供 SNI 与 TLS 版本/密码套件/ALPN；`caddy validate` 读取证书但不监听端口，不产生网络访问日志。

### 2. Caddyfile：命名匹配器 `@allowed` 三条件联合准入

本段定义 `@allowed`：UA 子串、URI 前缀与 TLS SNI 三条匹配器按逻辑与合并，缺一即不匹配。注释写明通配符、大小写、查询串与无 SNI 分支的边界，便于判读「为什么同一个 Host 的请求有的进反代、有的落诱饵」。

```caddyfile
# <CADDYFILE> 第 2/5 段：命名匹配器 @allowed 三条件联合准入
	# 命名匹配器 @allowed 中不同匹配器行按「与」合并：三项必须同时成立。
	# 只有同一行内的多个参数才是「或」；因此任一条件缺失都会落入兜底诱饵。
	@allowed {
		# header User-Agent "*<UA_TOKEN>*"：星号包裹的值按 glob 子串匹配，
		# 允许 UA 带前后缀；<UA_TOKEN> 是靶场固定标记，不含真实凭据，
		# 且会出现在 user_agent 日志字段中，归档前需脱敏。
		header User-Agent "*<UA_TOKEN>*"

		# path /<URI_PREFIX>/*：要求规范化路径以 /<URI_PREFIX>/ 开头，
		# 故 /<URI_PREFIX> 本身与 /<URI_PREFIX>other 均不命中；查询串不参与匹配。
		# 通配符是否跨 '/' 匹配多级子路径以目标 Caddy 2.7+ 的 path/glob 实现为准。
		path /<URI_PREFIX>/*

		# expression 使用 CEL；{http.request.tls.server_name} 取 ClientHello 的 SNI。
		# 严格字符串相等且大小写敏感；无 SNI（明文 HTTP、省略 SNI 或 ECH）时为空串，
		# 表达式为假并落诱饵。<ALLOWED_SNI> 须与 <CERT_PEM> 的 SAN DNS 名一致。
		expression {http.request.tls.server_name} == "<ALLOWED_SNI>"
	}
```
条件：见卡头前提；`<UA_TOKEN>` 与 `<URI_PREFIX>` 不含正则元字符，客户端须在 TLS ClientHello 中明文发送 `<ALLOWED_SNI>`。
检测/噪声：SNI、UA、路径三者任意组合不符均产生一条 `status=200`、`size` 等于诱饵页大小的访问日志；SNI 缺失或 ECH 隐藏 SNI 时 `request.tls.server_name` 为空，形成「443 有请求但无 SNI」的探测特征。

### 3. Caddyfile：有序 `route @allowed` 反向代理

本段用 `route @allowed { reverse_proxy <C2_UPSTREAM> }` 承接三条件同时成立的请求。`route` 保留出现顺序且内部指令不重排，使这一分支先于兜底 `route` 执行；上游不可达时返回 502，不自动回退诱饵。

```caddyfile
# <CADDYFILE> 第 3/5 段：有序 route @allowed 反向代理
	# route 保留指令出现顺序，不受 Caddy 默认指令优先级重排影响；
	# 第一个 route 带 @allowed 匹配器，只有三条件同时满足才进入反代分支。
	route @allowed {
		# reverse_proxy 把请求转发到 <C2_UPSTREAM>（host:port，回环自建测试服务，如 127.0.0.1:8443）。
		# 默认原样转发 URI 与查询串、保留客户端 Host 头，并追加
		# X-Forwarded-For/Host/Proto；上游不可达时返回 502，不落入后续诱饵 route。
		reverse_proxy <C2_UPSTREAM>
	}
```
条件：见卡头前提；`<C2_UPSTREAM>` 须为靶场内自建上游测试服务且仅使用回环或隔离网段地址，进程对 443 与上游方向均有网络权限。
检测/噪声：命中请求在 `<ACCESS_LOG>` 中出现 `request.tls.server_name=<ALLOWED_SNI>`、`user_agent` 含 `<UA_TOKEN>`、`request.uri` 以 `/<URI_PREFIX>/` 开头；`status` 与 `size` 由上游决定，上游故障时 `status=502` 且仍带完整三条件，可区分「过滤拒绝」与「上游不可用」。

### 4. Caddyfile：兜底 `route` 与统一诱饵静态站

本段用无匹配器的第二个 `route` 承接所有未被 `@allowed` 命中的请求：先设定静态根目录，再内部改写到 `/decoy.html`，最后交给 `file_server` 返回同一份文件。要点是 `<DECOY_ROOT>/decoy.html` 必须存在且可读，否则兜底退化为 404/403。

```caddyfile
# <CADDYFILE> 第 4/5 段：兜底 route 与统一诱饵静态站
	# 第二个 route 不带匹配器，承接全部未被 @allowed 命中的请求
	# （含无 SNI、错 UA、错路径或三者组合异常）；必须排在反代 route 之后。
	route {
		# root * <DECOY_ROOT>：将本 route 的站点根目录指向靶场诱饵静态目录，
		# 仅在本 route 内生效，不影响前一段反代的上游请求路径。
		root * <DECOY_ROOT>

		# rewrite * /decoy.html：内部改写为同一诱饵页，不向客户端发 3xx 重定向；
		# 不同探测路径因此获得相同内容与相近响应大小，抹平路径差异。
		# 访问日志的 request.uri 在改写后通常记为 /decoy.html（可能保留查询串）。
		rewrite * /decoy.html

		# file_server：从 <DECOY_ROOT> 读取并发送 /decoy.html；
		# 若该文件缺失或不可读，则兜底返回 404/403，失去「同一诱饵页」特性。
		file_server
	}
```
条件：见卡头前提；`<DECOY_ROOT>/decoy.html` 须为靶场自制静态测试页，Caddy 进程对其有读权限；`<DECOY_ROOT>` 不含 `..` 越出工作目录。
检测/噪声：所有未命中请求返回 `status=200` 且 `size` 接近诱饵页固定大小，与反代响应的 `size`/`Content-Type` 形成差异；日志 `request.uri` 被改写为 `/decoy.html`，判读时不可只依赖原始探测路径。

### 5. Caddyfile：JSON 访问日志与站点块收尾

本段在 `:443` 站点块内打开 Caddy 原生 JSON 访问日志并闭合站点块。字段 `request.tls.server_name`、`request.host`、`request.uri`、`user_agent`、`status`、`size` 是后续判读与检测观测的核心；同时提示默认日志可能含请求头，靶场禁止携带真实凭据。

```caddyfile
# <CADDYFILE> 第 5/5 段：JSON 访问日志与站点块收尾
	# log 配置站点访问日志：format json 输出 Caddy 原生结构化 JSON Lines，
	# output file <ACCESS_LOG> 只写文件不写 stderr，父目录须对 Caddy 进程可写。
	log {
		output file <ACCESS_LOG>
		format json
	}

	# 判读字段：request.tls.server_name（TLS SNI，无 SNI 时缺失）、
	# request.host（HTTP Host 头）、request.uri（改写后的 URI）、
	# user_agent（UA 原文，含 <UA_TOKEN>）、status、size（响应体字节数）。
	# 默认日志还可能含 request.headers、resp_headers 与 duration_ms；
	# 靶场请求禁止带真实 Authorization/Cookie，归档前按 D02 第 4.3 节脱敏。
	# 本块同时闭合 :443 站点；未在 log 中配置 roll，长时间运行须自行清理或轮转。
}
```
条件：见卡头前提；`<ACCESS_LOG>` 父目录可写、日志文件仅当前用户可读写；日志不提交入库。
检测/噪声：每行一个 JSON 对象，可用 `jq -c .` 校验；`request.tls.server_name` 与 `request.host` 不一致、`user_agent` 含 <UA_TOKEN> 但 SNI 不符、或反代与诱饵 `size` 双峰分布，均为可观测的异常组合。

### 6. 辅助脚本：文件头、D02 配置入口与默认值

本段与后续四段组成 `caddy-lab-setup.sh`（独立文件，按序拼合）。先声明脚本用途、Bash 严格模式、九个占位符的靶场默认值与 `die` 错误处理，再解析子命令与全局选项；任何错误按 D02 退出码 0–4 与 `E_*` 短码输出，不写真实地址或凭据。

```bash
#!/usr/bin/env bash
# caddy-lab-setup.sh 第 1/6 段：文件头、D02 默认值与错误处理
# 用途：在隔离靶场渲染 Caddyfile 模板、生成自签证书、校验配置并汇总 JSON 访问日志。
# 输入：<CADDYFILE>.in 模板（本卡 Caddyfile 第 1–5 段拼合）、cskf.json 与 CSKF_* 环境变量。
# 输出：<CADDYFILE>、靶场 PEM 证书/私钥与 stdout 判读摘要；失败按 D02 退出码 1–4 返回。
set -euo pipefail

# 九个占位符的靶场默认值：仅回环地址、.test 保留域名与工作目录相对路径。
DEFAULT_CERT_PEM="./certs/lab.crt"
DEFAULT_KEY_PEM="./certs/lab.key"
DEFAULT_ALLOWED_SNI="c2.lab.test"
DEFAULT_UA_TOKEN="cskf-lab-agent"
DEFAULT_URI_PREFIX="api/v1"
DEFAULT_C2_UPSTREAM="127.0.0.1:8443"
DEFAULT_DECOY_ROOT="./decoy"
DEFAULT_ACCESS_LOG="./caddy-access.jsonl"
DEFAULT_CADDYFILE="./Caddyfile"
DEFAULT_CONFIG="./cskf.json"

# die：统一输出「短码: 说明」到 stderr 并按 D02 第 5.1 节退出码结束。
# 输入 code（1–4）与 shortCode（E_*）；不打印任何配置原文或私钥内容。
die() {
    local code="$1" short="$2" msg="$3"
    printf '%s: %s\n' "$short" "$msg" >&2
    exit "$code"
}

# print_help：输出用法到 stdout，不读取配置文件、不写任何文件。
print_help() {
    cat <<'EOF'
Usage: caddy-lab-setup.sh <render|cert|validate|logstats|cleanup|help> [--config <path>] [--<field> <value>] [--force]
  fields: cert-pem key-pem allowed-sni ua-token uri-prefix c2-upstream decoy-root access-log caddyfile
  四层优先级：命令行 > CSKF_* 环境变量 > JSON 配置文件 > 脚本默认值。
EOF
}

# 校验依赖版本下限：缺失 python3/openssl/jq/caddy 时按对应子命令再检查，
# 这里只确认渲染所需的 Python 3.11+ 可用，避免中途写出半成品配置。
command -v python3 >/dev/null 2>&1 || die 2 E_INTERNAL "python3 is required for config rendering"
```
条件：见卡头前提；仅在隔离靶场工作目录执行，脚本只读命令行与环境变量，不自动联网或启动服务。
检测/噪声：`--help` 不读配置、不写文件；缺依赖时仅输出 `E_INTERNAL` 短码，不产生访问日志或监听行为。

### 7. 辅助脚本：四层配置合并、格式校验与渲染 `<CADDYFILE>`

本段把命令行、`CSKF_*` 环境变量、JSON 配置与脚本默认值按 D02 优先级合并为导出变量，逐项校验格式与安全边界，再用 Python 的逐字替换把 `<CADDYFILE>.in` 渲染为 `<CADDYFILE>`。替换后检查无残留 `<...>` 占位符，避免带占位符的配置被 Caddy 误读。

```bash
# caddy-lab-setup.sh 第 2/6 段：四层配置合并、格式校验与渲染 <CADDYFILE>
# load_config：合并四层配置并导出 VAL_* 变量，供各子命令使用。
# 输入命令行参数数组；输出导出变量；显式 --config 缺失退 1，JSON 非法退 3，取值越界退 1。
load_config() {
    local cfg_file="$DEFAULT_CONFIG" field tmp
    export CSKF_LAB_CONFIG_EXPLICIT=0
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --config) [ "$#" -ge 2 ] || die 1 E_ARG "--config requires a value"
                cfg_file="$2"; export CSKF_LAB_CONFIG_EXPLICIT=1; shift 2 ;;
            --cert-pem|--key-pem|--allowed-sni|--ua-token|--uri-prefix|--c2-upstream|--decoy-root|--access-log|--caddyfile)
                [ "$#" -ge 2 ] || die 1 E_ARG "$1 requires a value"
                field="${1#--}"; field="${field//-/_}"
                export "CLI_${field^^}=$2"; shift 2 ;;
            *) die 1 E_ARG "unknown option: $1" ;;
        esac
    done
    # 用 Python 解析 JSON 与环境变量并写入临时文件，避免 shell eval 解释特殊字符。
    tmp="$(mktemp)" || die 4 E_PERM "cannot create temp file"
    python3 - "$cfg_file" >"$tmp" <<'PY' || { rc=$?; rm -f "$tmp"; exit "$rc"; }
import json, os, sys
cfg_path = sys.argv[1]
fields = {
    "cert_pem": os.environ.get("CSKF_CERT_PEM", "./certs/lab.crt"),
    "key_pem": os.environ.get("CSKF_KEY_PEM", "./certs/lab.key"),
    "allowed_sni": os.environ.get("CSKF_ALLOWED_SNI", "c2.lab.test"),
    "ua_token": os.environ.get("CSKF_UA_TOKEN", "cskf-lab-agent"),
    "uri_prefix": os.environ.get("CSKF_URI_PREFIX", "api/v1"),
    "c2_upstream": os.environ.get("CSKF_C2_UPSTREAM", "127.0.0.1:8443"),
    "decoy_root": os.environ.get("CSKF_DECOY_ROOT", "./decoy"),
    "access_log": os.environ.get("CSKF_ACCESS_LOG", "./caddy-access.jsonl"),
    "caddyfile": os.environ.get("CSKF_CADDYFILE", "./Caddyfile"),
}
explicit = os.environ.get("CSKF_LAB_CONFIG_EXPLICIT") == "1"
if os.path.exists(cfg_path):
    with open(cfg_path, "r", encoding="utf-8") as fh:
        raw = fh.read()
    if raw.startswith("\ufeff"):
        print("E_JSON: UTF-8 BOM not allowed", file=sys.stderr); sys.exit(3)
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        print("E_JSON: invalid JSON config", file=sys.stderr); sys.exit(3)
    if not isinstance(data, dict):
        print("E_JSON: top-level must be an object", file=sys.stderr); sys.exit(3)
    for key in fields:
        if key in data:
            if not isinstance(data[key], str):
                print("E_VERIFY: field must be string: " + key, file=sys.stderr); sys.exit(3)
            fields[key] = data[key]
elif explicit:
    print("E_ARG: explicit --config does not exist", file=sys.stderr); sys.exit(1)
for key in fields:
    cli = os.environ.get("CLI_" + key.upper())
    if cli is not None:
        fields[key] = cli
print("\n".join("VAL_%s=%s" % (k.upper(), v) for k, v in fields.items()))
PY
    # 逐行导出 VAL_*；只按首个 '=' 切分键与值，路径中的 '=' 不被截断。
    while IFS= read -r line; do
        export "${line%%=*}=${line#*=}"
    done < "$tmp"
    rm -f "$tmp"
}

# validate_config：校验合并后的九个字段格式与安全边界，失败按 D02 退出 1 或 4。
# 输入 VAL_* 导出变量；无返回值；路径拒绝 '..' 越界，上游仅允许回环或隔离网段。
validate_config() {
    [[ "$VAL_ALLOWED_SNI" =~ ^[a-z0-9.-]+$ ]] && [[ ${#VAL_ALLOWED_SNI} -le 253 ]] || die 1 E_ARG "invalid ALLOWED_SNI"
    [[ "$VAL_UA_TOKEN" =~ ^[A-Za-z0-9._~-]{1,64}$ ]] || die 1 E_ARG "invalid UA_TOKEN"
    [[ "$VAL_URI_PREFIX" =~ ^[A-Za-z0-9._~-]{1,128}$ ]] || die 1 E_ARG "invalid URI_PREFIX"
    [[ "$VAL_C2_UPSTREAM" =~ ^(127\.0\.0\.1|10\.[0-9.]+|192\.168\.[0-9.]+|172\.(1[6-9]|2[0-9]|3[01])\.[0-9.]+):[0-9]{1,5}$ ]] || die 1 E_ARG "C2_UPSTREAM must be loopback/private host:port"
    for p in "$VAL_CERT_PEM" "$VAL_KEY_PEM" "$VAL_DECOY_ROOT" "$VAL_ACCESS_LOG" "$VAL_CADDYFILE"; do
        [[ ${#p} -le 260 && "$p" != *".."* ]] || die 1 E_ARG "invalid path field"
    done
    [ -f "$VAL_DECOY_ROOT/decoy.html" ] || die 1 E_ARG "decoy.html missing under DECOY_ROOT"
}

# cmd_render：把 <CADDYFILE>.in 模板中的九个占位符逐字替换为校验后的值。
# 输入 VAL_* 与模板文件；输出 <CADDYFILE>；模板缺失或残留占位符退出 1，写盘被拒退出 4。
cmd_render() {
    local tpl="${VAL_CADDYFILE}.in"
    [ -f "$tpl" ] || die 1 E_ARG "template not found: $tpl"
    python3 - "$tpl" "$VAL_CADDYFILE" <<'PY' || exit $?
import os, re, sys
tpl, out = sys.argv[1], sys.argv[2]
mapping = {
    "<CERT_PEM>": os.environ["VAL_CERT_PEM"],
    "<KEY_PEM>": os.environ["VAL_KEY_PEM"],
    "<ALLOWED_SNI>": os.environ["VAL_ALLOWED_SNI"],
    "<UA_TOKEN>": os.environ["VAL_UA_TOKEN"],
    "<URI_PREFIX>": os.environ["VAL_URI_PREFIX"],
    "<C2_UPSTREAM>": os.environ["VAL_C2_UPSTREAM"],
    "<DECOY_ROOT>": os.environ["VAL_DECOY_ROOT"],
    "<ACCESS_LOG>": os.environ["VAL_ACCESS_LOG"],
    "<CADDYFILE>": os.environ["VAL_CADDYFILE"],
}
try:
    with open(tpl, "r", encoding="utf-8") as fh:
        text = fh.read()
    for token, value in mapping.items():
        text = text.replace(token, value)
    left = re.findall(r"<[A-Z][A-Z0-9_]*>", text)
    if left:
        print("E_ARG: unreplaced placeholder(s): " + ", ".join(sorted(set(left))), file=sys.stderr)
        sys.exit(1)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(text)
except OSError as exc:
    print("E_PERM: cannot render caddyfile: " + str(exc), file=sys.stderr)
    sys.exit(4)
PY
    printf 'E_OK: rendered %s\n' "$VAL_CADDYFILE"
}
```
条件：见卡头前提；模板 `<CADDYFILE>.in` 由本卡 `<CADDYFILE>` 第 1–5 段拼合而成；`<DECOY_ROOT>/decoy.html` 须预先由靶场自写静态页放置；渲染只处理文本，不执行配置中的任何指令。
检测/噪声：渲染仅在本地写 `<CADDYFILE>` 文本，不启动监听、不访问上游；`E_ARG`/`E_JSON`/`E_PERM` 输出不含证书内容、私钥或真实令牌。

### 8. 辅助脚本：生成靶场自签测试证书

本段用 OpenSSL 3.5 LTS 生成仅覆盖 `<ALLOWED_SNI>` 的自签测试证书与私钥，并把私钥权限收紧为 `0600`。默认拒绝覆盖已有私钥（需 `--force`），避免误删环境原有材料；证书 SAN 与 `<ALLOWED_SNI>` 一致才能保证客户端 TLS 校验和 `@allowed` 表达式同时成立。

```bash
# caddy-lab-setup.sh 第 3/6 段：生成靶场自签测试证书
# cmd_cert：为 <ALLOWED_SNI> 生成靶场自签 PEM 证书与私钥并核对 SAN。
# 输入 VAL_CERT_PEM/VAL_KEY_PEM/VAL_ALLOWED_SNI 与 --force 标志；
# 输出证书与 0600 私钥；已有私钥且无 --force 退 1，权限调整或写入失败退 4。
cmd_cert() {
    local force="$1"
    # 默认不覆盖已有私钥，防止误毁靶场既有测试材料；--force 才允许重新生成。
    if [ -e "$VAL_KEY_PEM" ] && [ "$force" != "1" ]; then
        die 1 E_ARG "key already exists: $VAL_KEY_PEM (use --force to replace)"
    fi
    # 创建证书目录并限制为当前用户可访问，避免私钥落在公共目录。
    mkdir -p "$(dirname "$VAL_KEY_PEM")" || die 4 E_PERM "cannot create cert directory"
    chmod 700 "$(dirname "$VAL_KEY_PEM")" || die 4 E_PERM "cannot restrict cert directory"
    # 仅使用靶场 <ALLOWED_SNI> 作为 CN 与 DNS SAN；-noenc 不设口令，
    # 有效期 90 天、RSA 2048、SHA-256 足够离线靶场验证，不写真实域名。
    openssl req -x509 -newkey rsa:2048 -sha256 -days 90 -noenc \
        -keyout "$VAL_KEY_PEM" -out "$VAL_CERT_PEM" \
        -subj "/CN=$VAL_ALLOWED_SNI" \
        -addext "subjectAltName=DNS:$VAL_ALLOWED_SNI" \
        -addext "basicConstraints=critical,CA:FALSE" \
        -addext "keyUsage=critical,digitalSignature,keyEncipherment" \
        -addext "extendedKeyUsage=serverAuth" >/dev/null 2>&1 \
        || die 3 E_VERIFY "openssl cert generation failed"
    # 私钥仅当前服务用户可读；Caddy 以其他用户运行时需改为该用户可读并复核权限。
    chmod 600 "$VAL_KEY_PEM" || die 4 E_PERM "cannot chmod 600 private key"
    # 打印主体与 SAN 供人工核对是否与 <ALLOWED_SNI> 一致，不输出私钥内容。
    openssl x509 -in "$VAL_CERT_PEM" -noout -subject -ext subjectAltName \
        || die 3 E_VERIFY "cannot inspect generated certificate"
    printf 'E_OK: lab self-signed cert generated for %s\n' "$VAL_ALLOWED_SNI"
}
```
条件：见卡头前提；仅在隔离靶场生成自签证书，OpenSSL 3.5 LTS；`<ALLOWED_SNI>` 须为靶场 `.test` 域名或实验环境自有域名，不签发真实域名证书。
检测/噪声：纯本机文件生成，不产生网络流量、不触发公开证书透明日志；主机文件审计可见 `openssl` 进程与 `0600` 私钥文件创建，证书 SAN 只含 `<ALLOWED_SNI>`。

### 9. 辅助脚本：Caddyfile 格式化与配置校验

本段依次执行 `caddy fmt --diff <CADDYFILE>` 与 `caddy validate --config <CADDYFILE> --adapter caddyfile`。`caddy fmt --diff` 无输出表示格式已规范化；`caddy validate` 会解析站点、匹配器与 TLS 证书但不监听端口，适合在不影响 443 服务的前提下先做静态校验。

```bash
# caddy-lab-setup.sh 第 4/6 段：Caddyfile 格式化与配置校验
# cmd_validate：执行格式差异检查与 Caddyfile 配置校验，不启动监听。
# 输入 VAL_CADDYFILE；输出校验结果到 stdout；格式未规范化退 3，配置非法退 3，可执行文件缺失退 2。
cmd_validate() {
    command -v caddy >/dev/null 2>&1 || die 2 E_INTERNAL "caddy binary not found"
    [ -f "$VAL_CADDYFILE" ] || die 1 E_ARG "Caddyfile not found: $VAL_CADDYFILE"
    # caddy fmt --diff 输出非空说明文件未按规范格式化；Caddy 自身可能仍返回 0。
    local diff_out
    diff_out="$(caddy fmt --diff "$VAL_CADDYFILE")" || die 3 E_VERIFY "caddy fmt --diff failed"
    if [ -n "$diff_out" ]; then
        printf '%s\n' "$diff_out"
        die 3 E_VERIFY "Caddyfile is not formatted; run caddy fmt --overwrite"
    fi
    # caddy validate 解析 TLS 证书/私钥、匹配器与路由，但不绑定端口、不处理请求。
    # Caddy 自身失败返回 1，此处统一映射为 D02 校验失败退出码 3（E_VERIFY）。
    if ! caddy validate --config "$VAL_CADDYFILE" --adapter caddyfile; then
        die 3 E_VERIFY "caddy validate rejected the configuration"
    fi
    printf 'E_OK: caddy fmt --diff clean; caddy validate passed\n'
}
```
条件：见卡头前提；`<CERT_PEM>`/`<KEY_PEM>` 已存在且匹配，`<DECOY_ROOT>/decoy.html` 已就位；Caddy 2.7+ 在 `PATH` 中，`validate` 不绑定 443 端口。
检测/噪声：校验过程不产生 `<ACCESS_LOG>` 条目与网络流量；输出仅含格式差异、Caddy 自身诊断与 `E_VERIFY` 短码，不打印私钥、令牌或真实主机信息。

### 10. 辅助脚本：JSON 日志判读与子命令分发

本段读取 `<ACCESS_LOG>` 的 Caddy 原生 JSON 日志，按 `request.tls.server_name`、`user_agent`、`request.uri`、`status`、`size` 汇总命中反代与落诱饵的分布，并给出子命令入口。判读只是线索：诱饵 `request.uri` 被改写为 `/decoy.html`，需结合 `status`/`size` 与三条件字段共同判断，规则名与阈值写卡时回填。

```bash
# caddy-lab-setup.sh 第 5/6 段：JSON 日志判读与子命令分发
# cmd_logstats：只读汇总 <ACCESS_LOG>，区分三条件命中与诱饵回退，不修改日志。
# 输入 VAL_ACCESS_LOG/VAL_ALLOWED_SNI/VAL_UA_TOKEN/VAL_URI_PREFIX；
# 输出 stdout 计数与大小分布；日志缺失或 JSON 非法按 D02 退出 1 或 3。
cmd_logstats() {
    [ -f "$VAL_ACCESS_LOG" ] || die 1 E_ARG "access log not found: $VAL_ACCESS_LOG"
    command -v jq >/dev/null 2>&1 || die 2 E_INTERNAL "jq 1.7+ is required"
    jq -e . "$VAL_ACCESS_LOG" >/dev/null 2>&1 || die 3 E_VERIFY "invalid JSONL in access log"
    # 同时核对三条件字段：SNI 精确相等、UA 含标记、URI 以前缀开头；
    # request.uri 在诱饵分支被 rewrite 为 /decoy.html，故命中数只作近似分类。
    # jq -s 一次读入全部 JSONL 对象：命中数、诱饵数、上游 502 数与响应大小集合。
    jq -s -r --arg sni "$VAL_ALLOWED_SNI" --arg ua "$VAL_UA_TOKEN" \
              --arg uri "/$VAL_URI_PREFIX/" '
        def hit:
          (.request.tls.server_name // "") == $sni
          and ((.user_agent // "") | contains($ua))
          and ((.request.uri // "") | startswith($uri));
        map(select(hit)) as $hits
        | (length - ($hits | length)) as $fallback
        | ($hits | map(select(.status == 502)) | length) as $bad_gw
        | ([.[] | select((.request.tls.server_name // "") != $sni)] | length) as $sni_odd
        | ([.[] | .size] | unique) as $sizes
        | "total=\(length) policy_hit=\($hits | length) fallback=\($fallback) upstream_502=\($bad_gw) sni_mismatch=\($sni_odd) sizes=\($sizes | join(","))"
    ' "$VAL_ACCESS_LOG" || die 3 E_VERIFY "jq aggregation failed"
}

# main：子命令分发；先 load_config 做四层合并，再按子命令调用对应职责函数。
# 输入命令行参数；输出由子命令决定；未知子命令退出 1（E_ARG）。
main() {
    local sub="${1:-help}"
    [ "$#" -gt 0 ] && shift || true
    case "$sub" in
        help|--help|-h) print_help; return 0 ;;
        render|cert|validate|logstats|cleanup) : ;;
        *) die 1 E_ARG "unknown subcommand: $sub" ;;
    esac
    load_config "$@"
    # cleanup 可在部分产物已删除时再次运行，因此跳过前置文件存在性校验。
    [ "$sub" = "cleanup" ] || validate_config
    local force=0
    for arg in "$@"; do [ "$arg" = "--force" ] && force=1; done
    case "$sub" in
        render)   cmd_render ;;
        cert)     cmd_cert "$force" ;;
        validate) cmd_validate ;;
        logstats) cmd_logstats ;;
        cleanup)  cmd_cleanup ;;
    esac
}

# 脚本执行入口：仅当直接运行本脚本时分发子命令，便于被其他靶场脚本 source 复用。
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
```
条件：见卡头前提；仅在 Caddy 运行并写完 `<ACCESS_LOG>` 后使用 `logstats`，`jq` 1.7+ 可用；`--force` 只在 `cert` 子命令生效。
检测/噪声：`logstats` 只读汇总计数与 `size` 集合，不输出单条 UA 原文、客户端 IP 或请求头，避免二次扩散日志中的敏感字段；上游 502 与 SNI 不符计数分别对应「上游故障」和「SNI 异常探测」两类分支。

### 11. 辅助脚本：靶场产物清理与回滚

本段提供 `cleanup` 子命令，按固定清单删除本卡生成的渲染配置、模板、证书、私钥、访问日志与诱饵页，并复验 443 端口不再由靶场 Caddy 监听。脚本只删 `<CADDYFILE>`、`<CADDYFILE>.in`、`<CERT_PEM>`、`<KEY_PEM>`、`<ACCESS_LOG>` 与 `<DECOY_ROOT>/decoy.html` 这些本卡明确拥有的靶场产物，不触碰系统配置与其他服务。

```bash
# caddy-lab-setup.sh 第 6/6 段：靶场产物清理与回滚
# cmd_cleanup：删除本卡生成的靶场产物并复验 443 监听状态，不修改系统配置。
# 输入 VAL_* 路径；输出 stdout 删除清单与复验提示；删除被拒退出 4（E_PERM）。
cmd_cleanup() {
    local target
    # 只删除本卡明确拥有的靶场产物；空值或根目录路径直接拒绝，避免误删。
    for target in "$VAL_CADDYFILE" "${VAL_CADDYFILE}.in" \
                  "$VAL_CERT_PEM" "$VAL_KEY_PEM" "$VAL_ACCESS_LOG" \
                  "$VAL_DECOY_ROOT/decoy.html"; do
        [ -n "$target" ] && [ "$target" != "/" ] || die 1 E_ARG "unsafe cleanup path"
        if [ -e "$target" ]; then
            rm -f -- "$target" || die 4 E_PERM "cannot remove: $target"
            printf 'removed: %s\n' "$target"
        fi
    done
    # 仅在诱饵目录为空时删除该目录；目录内还有自建文件则保留并提示人工核对。
    rmdir -- "$VAL_DECOY_ROOT" 2>/dev/null || true
    # 复验 443 是否仍被监听：ss 缺失时跳过端口检查，不伪造通过结论。
    if command -v ss >/dev/null 2>&1; then
        if ss -lntp 2>/dev/null | grep -q ':443[[:space:]]'; then
            printf 'WARN: 443 still listening; check original service or caddy process\n'
        else
            printf 'E_OK: 443 not listening; lab artifacts cleaned\n'
        fi
    else
        printf 'E_OK: lab artifacts cleaned; ss unavailable, verify 443 manually\n'
    fi
}
```
条件：见卡头前提；执行前应先停止自建 `caddy run` 进程，避免服务继续持有已删除的证书或日志文件；`<CADDYFILE>` 等路径须为本卡靶场临时产物，不指向系统配置或共享目录。
检测/噪声：删除动作本身不产生网络流量；`ss` 复验只读取本地监听表，不访问外部服务；若 443 仍有监听则输出 WARN 提示人工核对，不自动结束他人进程。

### 12. 诱饵静态页：`<DECOY_ROOT>/decoy.html`

本段给出 `<DECOY_ROOT>/decoy.html` 的靶场自制静态页，供兜底 `route` 的 `file_server` 返回。页面刻意保持固定内容与可预期的响应大小，不含真实站点品牌、外链、脚本或外部资源，使未命中请求在 `status` 与 `size` 上形成稳定基线，便于防守方识别过滤边界。

```html
<!DOCTYPE html>
<!-- decoy.html 第 1/1 段：靶场统一诱饵静态页，放置于 <DECOY_ROOT>/decoy.html -->
<!-- 用途：所有未命中 @allowed 的请求经 rewrite * /decoy.html 后由 file_server 返回本页。 -->
<!-- 输入：无动态参数、无外部资源；输出：固定 HTML 正文，status=200 且 size 稳定。 -->
<!-- 边界：内容为靶场自制占位文本，不含真实品牌、域名、脚本、外链或第三方统计代码。 -->
<!-- 注释也计入响应体字节数：修改本页会改变诱饵 size 基线，需同步更新判读预期。 -->
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <!-- 禁止缓存，避免客户端或中间代理复用诱饵响应干扰大小判读。 -->
  <meta name="robots" content="noindex, nofollow">
  <title>Lab Decoy</title>
</head>
<body>
  <!-- 页面正文保持简短确定：相同内容对每条未命中请求返回同一 size。 -->
  <main>
    <h1>Lab Decoy Page</h1>
    <p>This is a static placeholder page for an isolated training lab.</p>
    <p>It contains no live service, no credentials, and no external links.</p>
  </main>
  <!-- 不加载 CSS/JS/图片：避免额外请求在访问日志中形成与诱饵无关的噪声。 -->
</body>
</html>
```
条件：见卡头前提；本页须在 `render`/`validate` 之前放入 `<DECOY_ROOT>`，且 Caddy 进程对文件有读权限；页面内容仅为靶场占位文本。
检测/噪声：未命中请求返回 `status=200`、`Content-Type` 为 `text/html` 且 `size` 等于本文件字节数；任何 404/403 都说明 `<DECOY_ROOT>` 或 `decoy.html` 路径、权限有误，而非策略差异。

### 13. 离线回环自检：`caddy-lab-probe.sh` 三条件矩阵

本段给出独立自检脚本，在 `127.0.0.1:443` 上用 `curl --resolve` 固定 SNI 解析，依次验证三条件全满足、UA 不符、路径不符、SNI 不符与 SNI 正确但 `Host` 变更五种情况，输出 `status`/`size` 并对照诱饵大小基线。脚本只发回环请求，不自称替代真实检测规则，结果仅用于核对过滤是否按预期生效。

```bash
#!/usr/bin/env bash
# caddy-lab-probe.sh 第 1/1 段：离线回环三条件自检矩阵
# 用途：在已授权隔离靶场核对 @allowed 与兜底诱饵的响应差异，不访问公网。
# 输入：环境变量 CSKF_ALLOWED_SNI/CSKF_UA_TOKEN/CSKF_URI_PREFIX/CSKF_C2_UPSTREAM；
# 输出：stdout 上每种组合的 status 与 size_download；参数缺失退 1，网络错误退 2。
set -euo pipefail

# 取靶场合并后的占位值；未设置时回退到与本卡 JSON 示例一致的靶场默认值。
ALLOWED_SNI="${CSKF_ALLOWED_SNI:-c2.lab.test}"
UA_TOKEN="${CSKF_UA_TOKEN:-cskf-lab-agent}"
URI_PREFIX="${CSKF_URI_PREFIX:-api/v1}"
DECOY_HOST="wrong.lab.test"

# probe：发一次回环 HTTPS 请求并打印「标签 status size」。
# 输入 label、sni、ua、host_header、path；-k 仅因靶场自签证书，
# 连接失败返回 2（E_NET），不解释响应体内容。
probe() {
    local label="$1" sni="$2" ua="$3" host_hdr="$4" path="$5"
    local out code
    out="$(curl -sS -k --resolve "${sni}:443:127.0.0.1" \
        --max-time 5 -o /dev/null -w '%{http_code} %{size_download}' \
        -A "$ua" -H "Host: ${host_hdr}" \
        "https://${sni}:443${path}")" || return 2
    code="${out%% *}"
    printf '%-22s status=%s size=%s\n' "$label" "$code" "${out#* }"
}

# main：按「基线诱饵 → 三条件命中 → 单项不符 → SNI/Host 分离」顺序执行矩阵。
# 输入无参数；输出各组合观测值；curl 失败或缺少必需命令时按 D02 退出码退出。
main() {
    command -v curl >/dev/null 2>&1 || { echo 'E_INTERNAL: curl 8.x required' >&2; exit 2; }
    [[ "$ALLOWED_SNI" =~ ^[a-z0-9.-]+$ && "$UA_TOKEN" =~ ^[A-Za-z0-9._~-]+$ ]] \
        || { echo 'E_ARG: invalid lab placeholder value' >&2; exit 1; }
    # 先用明确错误的 UA 取得诱饵大小基线，再与其他组合对比。
    probe 'decoy-baseline' "$ALLOWED_SNI" 'lab-probe-mismatch' "$ALLOWED_SNI" "/$URI_PREFIX/poll" || exit 2
    # 三条件同时满足：应进入反代，status/size 由 <C2_UPSTREAM> 决定。
    probe 'allowed-all-three' "$ALLOWED_SNI" "prefix-${UA_TOKEN}-suffix" "$ALLOWED_SNI" "/$URI_PREFIX/poll" || exit 2
    # 仅 UA 不符：应回到诱饵，size 接近基线。
    probe 'ua-mismatch' "$ALLOWED_SNI" 'lab-probe-other' "$ALLOWED_SNI" "/$URI_PREFIX/poll" || exit 2
    # 仅路径不符：应回到诱饵；日志 request.uri 通常显示 /decoy.html。
    probe 'path-mismatch' "$ALLOWED_SNI" "$UA_TOKEN" "$ALLOWED_SNI" '/not-in-prefix' || exit 2
    # 仅 SNI 不符：expression 为假；即使 Host/UA/路径都正确也回诱饵。
    probe 'sni-mismatch' "$DECOY_HOST" "$UA_TOKEN" "$ALLOWED_SNI" "/$URI_PREFIX/poll" || exit 2
    # SNI 正确、Host 变更且三条件满足：仍进入反代，展示 :443 不按 Host 过滤的观测面。
    probe 'host-variant' "$ALLOWED_SNI" "$UA_TOKEN" "$DECOY_HOST" "/$URI_PREFIX/poll" || exit 2
    echo 'E_OK: loopback probe matrix finished; compare sizes against decoy-baseline'
}

main "$@"
```
条件：见卡头前提；Caddy 已运行 `<CADDYFILE>`，`<C2_UPSTREAM>` 指向回环自建测试服务，`curl` 8.x 可用；`-k` 仅用于靶场自签证书，不得复制到生产校验。
检测/噪声：仅向 `127.0.0.1:443` 发 6 条回环请求，不访问公网；每次请求在 `<ACCESS_LOG>` 中留下 `request.tls.server_name`、`request.host`、`request.uri`、`user_agent`、`status`、`size` 六字段，可据此核对 `logstats` 计数与大小差异。

## 预期行为与失败分支

靶场运行前置：把 `<CADDYFILE>` 第 1–5 段拼合为 `<CADDYFILE>.in` 模板；在 `<DECOY_ROOT>` 放置自写 `decoy.html`；执行 `cert` → `render` → `validate` → `caddy run --config <CADDYFILE> --adapter caddyfile`。客户端用 `curl --resolve <ALLOWED_SNI>:443:127.0.0.1 -A '*<UA_TOKEN>*' https://<ALLOWED_SNI>/<URI_PREFIX>/poll` 等回环请求核对三条件，不访问真实域名与公网地址。

| 情况 | 系统行为与日志特征 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `SNI=<ALLOWED_SNI>`、`User-Agent` 含 `<UA_TOKEN>`、路径以 `/<URI_PREFIX>/` 开头 | 进入 `route @allowed` 反代到 `<C2_UPSTREAM>`；`request.tls.server_name` 等于 `<ALLOWED_SNI>`、`request.uri` 保留原路径、`status` 与 `size` 由上游决定 | 0（辅助） | `E_OK`（`render`/`validate` 通过；访问日志见反代响应） |
| 仅 UA 不符（或 UA 缺失/被改写） | 跳过 `@allowed`，兜底 `rewrite * /decoy.html` 与 `file_server` 返回诱饵页；`status=200`、`size` 接近诱饵页大小、`request.uri` 多为 `/decoy.html` | 0（请求） | `E_OK`（无错误码；检测侧记录 UA 异常） |
| 仅路径不符（如 `/<URI_PREFIX>` 本身、`/other` 或大小写变化） | 同上返回同一诱饵页；`request.uri` 经 rewrite 后通常不再显示原始探测路径 | 0（请求） | `E_OK`（检测侧结合 `status`/`size` 判读） |
| 仅 SNI 不符、无 SNI 或使用 ECH 隐藏 SNI | `expression` 为假，落诱饵；`request.tls.server_name` 为其他值或缺失，即使 `Host` 与 UA、路径都正确也不反代 | 0（请求） | `E_OK`（检测侧记录 SNI 异常） |
| SNI/Host/UA 组合异常（例如 SNI 正确但 `Host` 为任意值且三项条件均满足） | 仍进入反代；符合 `:443` 不限定 Host 的语义，是判读时需比对 `request.tls.server_name` 与 `request.host` 的原因 | 0（请求） | `E_OK`（检测侧记录同连接 SNI/Host 不一致） |
| 三条件满足但 `<C2_UPSTREAM>` 不可达或上游异常 | `reverse_proxy` 返回 502，**不会**落入兜底诱饵；日志仍带完整三条件字段且 `status=502` | 2（辅助映射） | `E_NET` / `E_INTERNAL`（可区分过滤拒绝与上游故障） |
| `<DECOY_ROOT>/decoy.html` 缺失或不可读 | 兜底 `file_server` 返回 404/403，未命中请求不再统一返回同一诱饵页；`render` 前置检查与 `validate` 会提示缺失 | 1 或 4 | `E_ARG` / `E_PERM` |
| `<CERT_PEM>`/`<KEY_PEM>` 缺失、PEM 损坏、密钥与证书不匹配 | `caddy validate` 失败，不启动服务；443 上无监听 | 3 | `E_VERIFY`（Caddy 自身返回 1，脚本归一为 3） |
| `caddy fmt --diff <CADDYFILE>` 输出非空 | 配置文件未按 Caddyfile 规范格式化；先用 `caddy fmt --overwrite` 再复验 | 3 | `E_VERIFY` |
| `:443` 被占用或绑定权限不足 | `caddy run` 启动失败；`validate` 因不绑定端口仍可能通过，需在启动阶段复核 | 4（权限）或 2（占用） | `E_PERM` / `E_INTERNAL` |
| `<ACCESS_LOG>` 父目录不可写 | Caddy 启动或写日志失败；缺失访问日志则无法做检测判读 | 4 | `E_PERM` |
| 显式 `--config` 不存在；JSON 非法；字段越界；模板残留 `<...>` 占位符 | 不写出 `<CADDYFILE>`，不启动服务 | 1 或 3 | `E_ARG` / `E_JSON` |
| `cert` 时 `<KEY_PEM>` 已存在且未传 `--force` | 拒绝覆盖已有私钥，不改动证书目录，避免误毁既有材料 | 1 | `E_ARG` |
| `logstats` 时 `<ACCESS_LOG>` 缺失或含非法 JSON 行 | 只读汇总中止，不改写日志；需先确认 Caddy 已启动并写完日志 | 1 或 3 | `E_ARG` / `E_VERIFY` |
| `caddy-lab-probe.sh` 的 `host-variant` 分支（SNI/UA/路径均满足但 `Host` 为其他值） | 仍按 `:443` 站点语义进入反代，验证 Host 不作为准入条件；日志呈现 `request.tls.server_name` 与 `request.host` 不一致 | 0（请求） | `E_OK`（检测侧记录 SNI/Host 不一致） |
| 请求带查询串且路径为 `/<URI_PREFIX>/poll?k=v` | `path` 只匹配路径部分，查询串原样由 `reverse_proxy` 转发到上游；诱饵分支查询串不决定响应内容 | 0（请求） | `E_OK`（访问日志 `request.uri` 含查询串） |
| 路径大小写变化（如 `/<URI_PREFIX>/POLL`）或 `<URI_PREFIX>` 缺少尾部 `/` | `path` 大小写敏感且要求 `/<URI_PREFIX>/` 前缀，因此落诱饵；与上游是否大小写不敏感无关 | 0（请求） | `E_OK`（路径探测噪声） |
| HTTPS 客户端省略 SNI 或启用 ECH | `expression` 取到空串或非 `<ALLOWED_SNI>`，落诱饵；`request.tls.server_name` 缺失或不匹配 | 0（请求） | `E_OK`（无 SNI/加密 SNI 观测） |
| `<ACCESS_LOG>` 长时间运行导致文件增长 | `log` 块未配置 `roll`，文件持续追加；需外部轮转或在清理步骤删除，避免占满磁盘 | 0（运行） | 无错误码；容量与权限告警由外部监控负责 |
| `--help` | 打印用法，不读配置、不渲染、不校验 | 0 | `E_OK` |

## 对应检测观测

以下观测点按库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.4 节「Host 与 SNI 不一致」、第 2.5 节「域前置与重定向」、第 3.4 节 Zeek 字段落地与第 6 节误报条件整理，字段口径衔接 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。本卡仅做文档核对，未在实机采集 Caddy 访问日志、Zeek 日志或抓包，成品规则名与阈值**写卡时回填**。

- **Caddy JSON 访问日志六字段联合判读**：`request.tls.server_name`、`request.host`、`request.uri`、`user_agent`、`status`、`size` 是核心。仅当三条件同时满足时请求进入反代，`status`/`size` 随上游变化；其余请求无论探测路径如何，经 `rewrite * /decoy.html` 后返回同一诱饵页，形成 `status=200` 且 `size` 集中在诱饵页固定长度附近的长尾。对同一 `<ALLOWED_SNI>` 与固定 `<UA_TOKEN>`，按 `size` 双峰分布区分「反代响应」与「诱饵响应」较只看状态码更有效；`request.uri` 在诱饵分支常被改写为 `/decoy.html`，须与 `status`/`size` 联用，不能只按原始路径匹配。精确阈值**写卡时回填**。
- **SNI/Host/UA 组合异常**：① `request.tls.server_name` 与 `request.host` 不一致（例如 SNI 为 `<ALLOWED_SNI>` 而 `Host` 为其他值）；② `user_agent` 含 `<UA_TOKEN>` 但 `request.tls.server_name` 不等于 `<ALLOWED_SNI>`，或反之；③ 443 上 `status=200` 但 `request.tls.server_name` 为空（无 SNI、省略 SNI 或 ECH 客户端），直接落诱饵；④ 同一源地址在短时间内遍历 UA、路径与 SNI 组合以试探准入规则。上述组合对应检测映射 §2.4、§2.5 的跨字段关联判据，Zeek 侧可用 `ssl.log` 的 `server_name` 与 `http.log` 的 `host`/`user_agent`/`status_code` 经 `uid` 对齐；误报条件见映射 §6（合法 CDN、共享虚拟主机也会出现 SNI/Host 不一致），须结合资产白名单降噪，不能仅凭单次不一致判定恶意。规则名与阈值**写卡时回填**。
- **响应大小差异与上游 502**：诱饵页 `<DECOY_ROOT>/decoy.html` 大小固定，正常反代响应大小由 D04 服务端决定；同一 `<URI_PREFIX>` 路径下反复出现两种截然不同的 `size` 与 `Content-Type`（`text/html` 与 `application/json`），是「过滤生效」的直接证据。三条件均满足却出现 `status=502`，说明上游 `<C2_UPSTREAM>` 不可用或探测触发了上游故障，不同于诱饵 200；诱饵目录缺文件时出现 404 属于配置错误而非过滤策略。规则名与阈值**写卡时回填**。
- **TLS 指纹与握手侧**：Caddy 在 443 终止 TLS，可在反向代理/流量采集侧观察 JA3/JA4（TLS ClientHello 指纹）、ALPN（`h2`/`http/1.1`）、TLS 版本与密码套件；`.test` 自签证书的 SAN 只含 `<ALLOWED_SNI>`，与 `request.host` 不一致时可辅助识别自建重定向器。`openssl s_client` 与 Zeek `ssl.log`/`x509.log` 可提供 `server_name`、证书主体与 `ja3`/`ja4` 等字段（具体字段随 Zeek 版本与脚本集变化，本机未采集，**写卡时回填**）。TLS 指纹只能作关联线索，不能单独定性，误报来自同版本客户端库共享。
- **进程与主机侧**：Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`）可记录 `caddy run --config <CADDYFILE> --adapter caddyfile`；Sysmon 3（`NetworkConnect`，默认禁用需选择性开启）记录 443 监听/出站到 `<C2_UPSTREAM>` 的连接；Sysmon 11/12（FileCreate/FileCreateStreamHash）可见 `<ACCESS_LOG>` 写入与 `<CADDYFILE>`、测试证书生成；若用审计规则监控 `<KEY_PEM>` 读取（事件 4663），可关联 Caddy 服务进程身份。字段见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)，规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1090.004`（Proxy: Domain Fronting，<https://attack.mitre.org/techniques/T1090.004/>；对应按 SNI/UA/路径条件把流量代理到上游并回退诱饵的重定向形态）与 `T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071.001/>；对应 443 上的 HTTPS/Web 通道）。库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.4、§2.5、§3.4、§6）；本卡专属检测规则条目、规则名与阈值**写卡时回填**，不编造未入库规则。

### 六字段组合观测矩阵

下表把清单行要求的六个字段组合成可迁移的分类判据；「条件齐备」指 `request.tls.server_name=<ALLOWED_SNI>`、`user_agent` 含 `<UA_TOKEN>`、`request.uri` 以 `/<URI_PREFIX>/` 开头三项同时成立。表中 `size` 差异只描述「反代响应大小随上游变化」与「诱饵页大小固定」的相对关系，不写死字节数或阈值，规则名与精确阈值**写卡时回填**。

| `request.tls.server_name` | `request.host` | `user_agent` | `request.uri` | `status` / `size` | 分类与判读 |
| --- | --- | --- | --- | --- | --- |
| `<ALLOWED_SNI>` | `<ALLOWED_SNI>` | 含 `<UA_TOKEN>` | `/<URI_PREFIX>/...` | 200/204 等，大小随上游 | 条件齐备，进入反代；与 D04 会话/任务语义一致 |
| `<ALLOWED_SNI>` | 其他值 | 含 `<UA_TOKEN>` | `/<URI_PREFIX>/...` | 同上，大小随上游 | 仍进入反代；`:443` 不限定 Host，属 SNI/Host 不一致观测面 |
| `<ALLOWED_SNI>` | 任意 | 不含 `<UA_TOKEN>` | `/<URI_PREFIX>/...` | 200，大小等于诱饵页 | UA 不符落诱饵；日志 `request.uri` 多为 `/decoy.html` |
| `<ALLOWED_SNI>` | 任意 | 含 `<UA_TOKEN>` | 其他路径 | 200，大小等于诱饵页 | 路径不符落诱饵；原始探测路径被内部改写抹去 |
| 其他值或缺失 | 任意 | 含 `<UA_TOKEN>` | `/<URI_PREFIX>/...` | 200，大小等于诱饵页 | SNI 不符或无 SNI/ECH 落诱饵；TLS 层条件优先 |
| `<ALLOWED_SNI>` | 任意 | 含 `<UA_TOKEN>` | `/<URI_PREFIX>/...` | 502 | 条件齐备但 `<C2_UPSTREAM>` 不可达，非过滤拒绝 |
| 任意 | 任意 | 任意 | `/decoy.html` | 404/403 | `<DECOY_ROOT>/decoy.html` 缺失或权限错误，需修配置 |

### 字段投影与误报降噪要点

- **最小投影字段**：归档或送检时只保留 `request.tls.server_name`、`request.host`、`request.uri`、`user_agent`、`status`、`size` 与时间戳，去掉 `request.headers`/`resp_headers`，防止把靶场 `<UA_TOKEN>` 与客户端头扩散到检测副本。用 `jq -c '{sni:.request.tls.server_name, host:.request.host, uri:.request.uri, ua:.user_agent, status, size}' <ACCESS_LOG>` 可在内存中派生投影，不修改原日志文件。
- **组合判据而非单字段判据**：单独的 `request.tls.server_name != request.host` 在合法 CDN、共享虚拟主机上常见，对应检测映射 §6 的误报条件；本卡的强判据是「同一时间窗内 `size` 呈双峰分布 + 某一簇稳定满足 `<ALLOWED_SNI>`/`<UA_TOKEN>`/`<URI_PREFIX>` 三条件 + 另一簇统一落到 `/decoy.html`」。再结合证书 SAN 仅含 `<ALLOWED_SNI>` 与客户端 JA3/JA4 指纹收敛范围，可减少对普通 Web 流量的误报。精确窗口、次数与大小聚类阈值**写卡时回填**。
- **区分配置故障与对抗行为**：三条件满足但 `status=502` 指向 `<C2_UPSTREAM>` 不可用；未命中请求出现 404/403 指向 `<DECOY_ROOT>/decoy.html` 缺失或权限错误；`caddy validate` 失败指向证书/私钥或 Caddyfile 语法错误。三者属于环境故障，不应计入「探测行为」告警，但在防守侧可作为重定向器可用性监控项。
- **证据状态边界**：上述字段与组合来自 Caddy 原生日志格式与文档核对，本卡未实机采集 Zeek `ssl.log`/`http.log`、Sysmon 事件或 TLS 指纹样本；检测映射中的规则名、阈值与具体告警标题**写卡时回填**，不编造未入库规则。

## 清理与回滚

- 停止服务：前台运行的 `caddy run` 按 Ctrl+C 退出；后台运行用 `pkill -f 'caddy run --config <CADDYFILE>'` 仅结束自建靶场进程，随后用 `ss -lntp | grep ':443'` 或 `curl -sS -o /dev/null -w '%{http_code}\n' https://<ALLOWED_SNI>/<URI_PREFIX>/poll --resolve <ALLOWED_SNI>:443:127.0.0.1` 复验 443 不再由本靶场监听或已恢复原服务。若此前由 systemd 托管，则 `systemctl stop <SERVICE_NAME>` 并核对 `systemctl is-active`，不直接 `pkill` 系统服务。
- 恢复配置与监听：若 443 上原有业务配置，先用 `cp -a <CADDYFILE> <CADDYFILE>.bak` 备份并记下原监听进程，测试结束后按备份恢复并 `caddy validate --config <CADDYFILE>.bak --adapter caddyfile` 复验；本卡新建的 `<CADDYFILE>.in`、`<CADDYFILE>` 与临时 `cskf.json` 在确认不再需要后删除。
- 删除测试材料：删除 `<CERT_PEM>`、`<KEY_PEM>`、`<ACCESS_LOG>`、`<DECOY_ROOT>/decoy.html` 及 `<DECOY_ROOT>` 临时目录、`caddy-lab-setup.sh` 临时脚本与 `<CADDYFILE>.in` 模板；日志与私钥不提交入库，归档前按 D02 第 4.3 节脱敏 `<UA_TOKEN>`、客户端 IP 与请求头。核对仓库只保留本卡 Markdown，无二进制、证书、私钥、日志或配置残留。
- 清除环境变量：Bash 执行 `unset CSKF_CERT_PEM CSKF_KEY_PEM CSKF_ALLOWED_SNI CSKF_UA_TOKEN CSKF_URI_PREFIX CSKF_C2_UPSTREAM CSKF_DECOY_ROOT CSKF_ACCESS_LOG CSKF_CADDYFILE CSKF_CONFIG CSKF_LAB_CONFIG_EXPLICIT`；PowerShell 执行 `Remove-Item Env:CSKF_CERT_PEM,Env:CSKF_KEY_PEM,Env:CSKF_ALLOWED_SNI,Env:CSKF_UA_TOKEN,Env:CSKF_URI_PREFIX,Env:CSKF_C2_UPSTREAM,Env:CSKF_DECOY_ROOT,Env:CSKF_ACCESS_LOG,Env:CSKF_CADDYFILE,Env:CSKF_CONFIG`；新开会话 `Get-ChildItem Env:CSKF_*` 或 `env | grep '^CSKF_'` 为空。
- 恢复采集配置：若临时启用 Sysmon 3、Zeek 或抓包采集，按 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 停掉采集会话、恢复原配置并删除 `.etl`/`.evtx`/`.log`/`.pcap` 副本；复验采集配置与测试前一致，且 `<ACCESS_LOG>` 不再增长。
- 一键清理与复验：停止自建 Caddy 后执行 `bash caddy-lab-setup.sh cleanup --config cskf.json` 删除本卡生成的 `<CADDYFILE>`、`<CADDYFILE>.in`、`<CERT_PEM>`、`<KEY_PEM>`、`<ACCESS_LOG>` 与 `<DECOY_ROOT>/decoy.html`，并用 `ss -lntp` 复验 443 无残留监听；若输出 `WARN: 443 still listening`，核对是原业务服务还是未停止的靶场 Caddy，仅结束自建进程，不自动结束他人进程。
- 交付前核对：确认本地仓库只保留本卡 Markdown；`cskf.json`、测试证书、私钥、访问日志、诱饵页与辅助脚本临时副本均已删除；`env | grep '^CSKF_'` 与 `Get-ChildItem Env:CSKF_*` 为空；`<CERT_PEM>` 与 `<KEY_PEM>` 若曾复制到其他靶场目录，一并按路径清单清理并复验文件不存在。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-99 需求行与完成标准。
- [协议与帧格式约定](../协议与帧格式约定.md)（D03）、[server/API契约](../server/API契约.md)（D04）、[nginx与iptables规则](../redirector/nginx与iptables规则.md)：上游协议口径与同主题重定向器配置写法参照。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.4、§2.5、§3.4、§6）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测、清理与相对链接，未复制其正文。
- [代码卡 README](../README.md)：代码卡目录用途说明；本次按限制只写目标卡文件，未改 README 与交接清单。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| Caddy 官方文档：Caddyfile 语法与 `route` / 匹配器 | <https://caddyserver.com/docs/caddyfile>、<https://caddyserver.com/docs/caddyfile/directives/route>、<https://caddyserver.com/docs/caddyfile/matchers> | Caddy 2.7+；`route` 保留出现顺序，命名匹配器多条件按与合并，`header`/`path`/`expression` 匹配语义 |
| Caddy 官方文档：`tls`、`reverse_proxy`、`root`、`rewrite`、`file_server`、`log` | <https://caddyserver.com/docs/caddyfile/directives/tls>、<https://caddyserver.com/docs/caddyfile/directives/reverse_proxy>、<https://caddyserver.com/docs/caddyfile/directives/root>、<https://caddyserver.com/docs/caddyfile/directives/rewrite>、<https://caddyserver.com/docs/caddyfile/directives/file_server>、<https://caddyserver.com/docs/caddyfile/directives/log> | `tls <CERT_PEM> <KEY_PEM>`、`reverse_proxy` 默认头与 502、`rewrite` 内部改写、`log { output file ...; format json }` |
| Caddy 官方 CLI：`caddy validate`、`caddy fmt`、`caddy run` | <https://caddyserver.com/docs/command-line> | `--config`、`--adapter caddyfile`、`--diff`、`--overwrite`；`validate` 不启动监听 |
| Caddy Releases | <https://github.com/caddyserver/caddy/releases> | D02 第 8 节基线 2.8+，核对时官方 2.11.9（2026-11-05）；许可 Apache-2.0 |
| OpenSSL 官方源与 `openssl req` | <https://www.openssl.org/source/>、<https://docs.openssl.org/master/man1/openssl-req/> | 3.5 LTS；`-x509`、`-addext subjectAltName`、`-noenc` 自签证书语法；3.0 起 Apache-2.0 |
| RFC 9110（HTTP Semantics）、RFC 6066（TLS SNI）、RFC 8446（TLS 1.3） | <https://www.rfc-editor.org/rfc/rfc9110.html>、<https://www.rfc-editor.org/rfc/rfc6066.html>、<https://www.rfc-editor.org/rfc/rfc8446.html> | `Host` 头语义、TLS `server_name` 扩展、TLS 1.3 与 ECH 对 SNI 可见性的影响 |
| MITRE ATT&CK：T1090.004、T1071.001 | <https://attack.mitre.org/techniques/T1090.004/>、<https://attack.mitre.org/techniques/T1071.001/> | Proxy: Domain Fronting；Application Layer Protocol: Web Protocols |
| Microsoft Learn：Sysmon 事件 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 ID 1、3、11、12、22 字段 |
| jq 文档与 curl 官网 | <https://jqlang.github.io/jq/manual/>、<https://curl.se/> | `jq -s`/`-r`/`--arg` JSONL 汇总；`curl --resolve` 回环 SNI 自检 |

### 核对口径与未核实项

- 已核对：Caddy 2.7+ 的 Caddyfile `route` 顺序保留语义、命名匹配器多条件按与合并、`:443` 站点地址语义、`tls <CERT_PEM> <KEY_PEM>`、`reverse_proxy` 保留 `Host` 与上游故障时 502、`rewrite` 内部改写、`log { output file ...; format json }` 输出字段，以及 `caddy validate`/`caddy fmt --diff` 的用途；占位符、四层注入、退出码 0–4 与短码按 D02 第 2、3、5、8 节核对。
- 未实机验证：本卡未安装并运行 Caddy 2.7+，因此未采集 `<ACCESS_LOG>` 实机样本、Zeek `ssl.log`/`http.log`、Sysmon 事件或 JA3/JA4 指纹；日志示例中的时间戳、UA 与 `size` 均为虚构示意值，不作为实测证据。证据状态保持 `文档核对`。
- 依版本需复核的细节：`path /<URI_PREFIX>/*` 中 `*` 是否跨 `/` 匹配多级子路径、`header User-Agent` 通配符值的大小写敏感性、`expression` 占位符在无 SNI 时的具体替换形式、`caddy fmt --diff` 在格式有差异时的退出码，以及 Caddy 默认访问日志是否包含 `size` 与 `request.headers` 的具体字段集合。上述细节按目标 Caddy 2.7+ 实际版本的官方文档与回环探测复验，不以本卡示意值代替。
- 规则缺口：本卡专属检测规则条目、规则名、大小聚类阈值与频率阈值均**写卡时回填**，不编造未入库规则；`T1090.004` 与 `T1071.001` 编号与名称仅作出处标注。

### 许可

本文与所附 Caddyfile 配置及 `caddy-lab-setup.sh` 为项目原创内容，采用 MIT 许可（项目补写），取得日期 2026-12-23。Caddy、OpenSSL、Microsoft、jq、curl 等产品名称与文档归各自发布方所有，RFC 归 IETF，ATT&CK 归 The MITRE Corporation，仅作出处标注，未复制其正文或代码。文中示例域名、IP、证书路径、UA 标记、时间戳与日志大小均为靶场占位值；不含真实 C2 地址、凭据、令牌、私钥或真实恶意代码。
