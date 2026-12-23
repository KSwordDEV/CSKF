# Cloudflare Tunnel 配置与访问策略（R-C2X-104）
语言/运行时：YAML + JSON + Bash + JavaScript ES2022（离线自检 `selftest.mjs` 用 Node.js 20+ ESM） ｜ 平台与架构：Linux x64（cloudflared connector 与本地回环测试服务）；离线自检在 Node.js 20+ 本机回环 ｜ 依赖与版本：cloudflared 2024.8+、Cloudflare Zero Trust（Self-hosted Access 应用与 Service Auth）、Node.js 20+（仅 `selftest.mjs`）、`jq` 1.7+（配置校验）；`selftest.mjs` 仅用 Node.js 内置模块 `node:fs`、`node:path` ｜ 前提与权限：Cloudflare 自有测试域与测试隧道、Zero Trust 账号；`/etc/cloudflared/<TUNNEL_ID>.json` 权限 0600；本地服务只监听 `127.0.0.1`；Access 策略不得留 Bypass；仅授权隔离靶场 ｜ 动作：`config.yml` 定义 `tunnel`/`credentials-file` 与三条有序 `ingress`（`<ALLOWED_HOST>` 的 `^/<URI_PREFIX>(/.*)?$` 转发 `http://127.0.0.1:<LOCAL_PORT>`、`<DECOY_HOST>` 转发 `http://127.0.0.1:<DECOY_PORT>`、末条 `http_status:404`）→ Zero Trust Access 为 `https://<ALLOWED_HOST>/<URI_PREFIX>` 建 Self-hosted 应用且仅允许 Service Auth 的 `<ACCESS_CLIENT_ID>` → 客户端带 `CF-Access-Client-Id`/`CF-Access-Client-Secret` 请求，匿名与旁路路径被拒 → `cloudflared tunnel ingress validate` 与 `ingress rule` 校验、`selftest.mjs` 离线断言 ｜ 占位符：`<TUNNEL_ID>`、`<ALLOWED_HOST>`、`<DECOY_HOST>`、`<URI_PREFIX>`、`<LOCAL_PORT>`、`<DECOY_PORT>`、`<ACCESS_CLIENT_ID>`、`<ACCESS_CLIENT_SECRET>`、`<CONFIG_YML>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-104，面向防守方与学习者，在隔离靶场与自有 Cloudflare 测试域上说明 Cloudflare Tunnel（cloudflared）与 Zero Trust Access 组合时的组成、运行条件、放行/拒绝口径与检测观测面。整卡由四个可拼合文件构成：`config.yml`（隧道与有序 ingress 规则）、`access-policy.json`（Self-hosted 应用与 Service Auth 策略声明）、`access-request.sh`（Service Token 请求与匿名/旁路探测）、`selftest.mjs`（Node.js 20+ 离线自检，用 D02 四层配置渲染模板并断言规则顺序、Access 前置与请求矩阵）。`cloudflared tunnel ingress validate` 与 `ingress rule` 是官方静态校验入口；`selftest.mjs` 不连接 Cloudflare、不启动 tunnel、不读取 credentials 私钥，只在内存与本机文件上核对模板。

边界：只用自有测试域、自有 Zero Trust 账号、测试隧道与自建回环服务；本地服务只监听 `127.0.0.1`；credentials 文件权限 0600；Access 策略不得留 Bypass；不写真实域名、公网 IP、令牌、密钥、Service Token 与外部服务地址；探针路径与测试值均为占位或靶场默认值。Access 保护与 ingress 过滤是两层独立控制，不能互相替代：ingress 的 `hostname`/`path` 只决定边缘转发到哪个回环服务，Service Auth 才是访问认证；本卡不提供绕过第三方站点或规避商业服务策略的做法。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。同目录隧道方案另见 R-C2X-103（frp 隧道与系统服务封装）；边缘过滤对照见 [Worker重定向与诱饵回退](../重定向器/Worker重定向与诱饵回退.md)（R-C2X-100）；帧与服务端契约见 [协议与帧格式约定](../协议与帧格式约定.md)（D03）与 [server/API契约](../server/API契约.md)（D04）。

证据状态：**文档核对**。模板与校验口径按交接需求行及 Cloudflare 公开文档静态核对，`selftest.mjs` 仅在 Node.js 20+ 本机回环验证模板渲染、规则顺序与策略求值；**未安装 cloudflared、未在 Cloudflare 账号创建测试隧道或 Access 应用、未采集边缘/Access/connector 日志**，因此不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **连接方向与 ingress 顺序**。cloudflared connector 主动向 Cloudflare 边缘建立持久出站长连接（QUIC/UDP 7844 优先，回退 HTTP2/TCP 443），边缘按 `ingress` **自上而下首个匹配规则**路由到连接器的本地回环服务；无需在防火墙开放入站端口。`ingress` 最后一条必须是无 `hostname`/`path` 的兜底规则（本卡为 `service: http_status:404`），否则 `cloudflared tunnel ingress validate` 会报缺少 catch-all；兜底规则之后不得再写任何规则。首条命中 `<ALLOWED_HOST>` 与 `^/<URI_PREFIX>(/.*)?$` 才转发 `<LOCAL_PORT>`，次条 `<DECOY_HOST>` 转发 `<DECOY_PORT>`，其余返回 404。
2. **`<URI_PREFIX>` 的格式与正则边界**。为使交接行的 `path: ^/<URI_PREFIX>(/.*)?$` 与 `https://<ALLOWED_HOST>/<URI_PREFIX>/probe` 同时成立，`<URI_PREFIX>` 定义为**不带首尾斜杠**的路径段（如 `api/v1`），只含 `[A-Za-z0-9_-/]`；写成 `/api/v1` 会得到 `^//api/v1(/.*)?$` 而永远不匹配。前缀中的 `.` 在正则里是通配符，应使用字母、数字、`-`、`_`、`/` 或先转义。Access 应用路径写 `/<URI_PREFIX>`，与 ingress 正则的边界对齐；请求 `/<URI_PREFIX>x/probe` 不匹配 `^/<URI_PREFIX>(/.*)?$`，落入兜底 404，避免兄弟前缀误放行。
3. **credentials 文件与权限**。`config.yml` 的 `credentials-file: /etc/cloudflared/<TUNNEL_ID>.json` 由 `cloudflared tunnel create` 生成，内容为 `AccountTag`、`TunnelID`、`TunnelName`、`TunnelSecret` 四个字段；文件权限必须为 `0600`、属主为运行 connector 的专用账户，不得提交入库或打印到日志。`tunnel: <TUNNEL_ID>` 必须与 credentials 的 `TunnelID` 一致；DNS 路由（`cloudflared tunnel route dns`）与本地 `config.yml` 是两个独立配置面，改 ingress 后需要重启或重载 connector 才生效。
4. **Access 前置与策略最小集**。Self-hosted 应用覆盖 `https://<ALLOWED_HOST>/<URI_PREFIX>`，只设一条 `allow` 策略，`include` 仅含 Service Auth 的 `<ACCESS_CLIENT_ID>`，`require`/`exclude`/`deny`/`bypass` 均为空；未命中 allow 的请求由 Access 返回 403，不产生源站请求。客户端在请求头带 `CF-Access-Client-Id: <ACCESS_CLIENT_ID>` 与 `CF-Access-Client-Secret: <ACCESS_CLIENT_SECRET>`，Secret 通过 `CSKF_ACCESS_CLIENT_SECRET` 运行时注入，不写进配置、脚本、命令行与日志。`<DECOY_HOST>` 不应纳入该 Access 应用，否则诱饵主机访问会先被 Access 拦成 403，无法观察诱饵回环服务。
5. **拒绝匿名与旁路路径的三层口径**。匿名请求（无两枚 `CF-Access-*` 头）或错误 Service Token 在 Access 层得到 403；带合法 Token 但路径超出 `/<URI_PREFIX>`（如 `/admin`）在 ingress 层落入 `http_status:404`；`<DECOY_HOST>` 的请求由次条规则进入 `http://127.0.0.1:<DECOY_PORT>`，这是预期的诱饵吸收而非防护失效。评估检测时要把「Access 403」「边缘 404 且无源站状态」「诱饵主机源站 200」分开统计，不能把 403 误当源站故障。
6. **Service Auth 的强度边界**。Service Token 是静态凭据，泄露即可在授权期内通过 Access；它不等同于双向 TLS 或短时用户会话。本卡只演示最小权限配置：测试后轮换或吊销 `<ACCESS_CLIENT_ID>`、删除应用与隧道、移除 DNS 记录；源站仍应校验自身业务鉴权并限制只监听回环，不应因为前面有 Access 就放松。
7. **本地配置与云端配置分离**。本卡所有 `<...>` 占位符在交给 `cloudflared` 或控制台前替换为自有测试值；`selftest.mjs` 读取 D02 的 `cskf.json` 与 `config.yml` 模板，在内存中渲染后做纯离线断言，因此仓库里的模板可以一直保留占位符。`--config` 未指定时默认读取 `./cskf.json`（不存在则跳过文件层），显式指定的 `<CONFIG_YML>` 不存在按 `E_ARG`（退出 1）；模板含未替换占位符或规则顺序错误按 `E_VERIFY`（退出 3）。

## 配置、占位符与日志

占位符按 D02 第 2 节与 R-C2X-104 需求行，只列本卡用到的项：D02 的 `<CONFIG_FILE>`、`<LOG_LEVEL>` 用于离线自检；其余九项为本卡按需求行声明（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。D02 字段与 `CSKF_*` 环境变量对应小写加下划线；`cloudflared` 与 Access 侧使用占位符原文，由操作者替换为自有测试值。

| 占位符 | 类型与默认值 | JSON 字段 / 环境变量 / 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- |
| `<TUNNEL_ID>`（本卡新增） | string，无默认值（必填）；十六进制隧道 ID | `tunnel_id` / `CSKF_TUNNEL_ID` / `--tunnel-id`；`config.yml` 的 `tunnel` 与 `credentials-file` 文件名 | 测试隧道标识；须与 credentials 的 `TunnelID` 一致 |
| `<ALLOWED_HOST>`（本卡新增） | host，默认 `lab.test`；小写 FQDN，≤253 字符，无端口、scheme 与路径 | `allowed_host` / `CSKF_ALLOWED_HOST` / `--allowed-host`；`config.yml` 首条 `hostname` 与 Access 应用 `domain` | 受保护主机；ingress 首条与 Access 应用共用同一主机 |
| `<DECOY_HOST>`（本卡新增） | host，默认 `decoy.lab.test`；小写 FQDN，与 `<ALLOWED_HOST>` 不同 | `decoy_host` / `CSKF_DECOY_HOST` / `--decoy-host`；`config.yml` 次条 `hostname` | 诱饵主机；不纳入 Access 应用，用于吸收未授权主机探测 |
| `<URI_PREFIX>`（本卡新增） | string，默认 `api/v1`；**无首尾斜杠**，仅 `[A-Za-z0-9_-/]`，1–256 字符，不含 `//`、`?`、`#` 与 `.` | `uri_prefix` / `CSKF_URI_PREFIX` / `--uri-prefix`；`config.yml` 的 `path: ^/<URI_PREFIX>(/.*)?$` 与 Access 应用 `path: /<URI_PREFIX>` | 唯一受保护路径前缀；同时约束 ingress 正则与 Access 应用路径 |
| `<LOCAL_PORT>`（D02 2.6 `<LOCAL_PORT>`） | uint16，默认 `8443`；1–65535 | `local_port` / `CSKF_LOCAL_PORT` / `--local-port`；`config.yml` 首条 `service: http://127.0.0.1:<LOCAL_PORT>` | 受保护回环服务端口；服务只监听 `127.0.0.1` |
| `<DECOY_PORT>`（本卡新增） | uint16，默认 `8444`；1–65535，与 `<LOCAL_PORT>` 不同 | `decoy_port` / `CSKF_DECOY_PORT` / `--decoy-port`；`config.yml` 次条 `service` | 诱饵回环服务端口；服务只监听 `127.0.0.1` |
| `<ACCESS_CLIENT_ID>`（本卡新增） | string，无默认值（必填）；Access Service Auth 的 Client ID | `access_client_id` / `CSKF_ACCESS_CLIENT_ID` / `--access-client-id`；策略 `include[0].sa.id` 与请求头 `CF-Access-Client-Id` | 唯一允许的服务身份；可出现在脱敏日志中，不是密钥 |
| `<ACCESS_CLIENT_SECRET>`（本卡新增，secret） | secret，无默认值（必填）；仅运行时注入，不写入 JSON 与命令行 | `access_client_secret`（留空表示不在文件提供）/ `CSKF_ACCESS_CLIENT_SECRET`（不设命令行）；请求头 `CF-Access-Client-Secret` | Service Token 的密钥部分；日志只记是否设置，绝不打印值；靶场结束轮换或吊销 |
| `<CONFIG_YML>`（本卡新增） | path，默认 `./config.yml`；`--config-yml` > `CSKF_CONFIG_YML` > 默认 | `config_yml` / `CSKF_CONFIG_YML` / `--config-yml` | `cloudflared tunnel ingress validate/rule --config <CONFIG_YML>` 的模板路径；显式指定不存在退出 1 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内）/ `CSKF_CONFIG` / `--config` | 仅 `selftest.mjs` 的四层配置入口；≤1 MiB、UTF-8 无 BOM、顶层对象 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` / `CSKF_LOG_LEVEL` / `--log-level` | `selftest.mjs` 的 `stderr` JSON Lines 过滤阈值 |

合并顺序：命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 默认值；`<ACCESS_CLIENT_SECRET>` 优先 `CSKF_ACCESS_CLIENT_SECRET`，不设命令行参数以免进入进程列表。未知字段只记 WARN 字段名，不打印值；JSON 字段类型不是字符串退出 3（`E_VERIFY`）；字段格式非法或必填项缺失退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、空文件、顶层非对象或超 1 MiB 退出 3（`E_JSON`）；配置文件存在但读取权限被拒退出 4（`E_PERM`）；未预期异常退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（只含本卡字段；合法 JSON，可用 `jq -e . cskf.json` 校验；`access_client_secret` 留空表示运行时注入；不含真实令牌、凭据与主机信息）：

```json
{
  "tunnel_id": "00000000000000000000000000000000",
  "allowed_host": "lab.test",
  "decoy_host": "decoy.lab.test",
  "uri_prefix": "api/v1",
  "local_port": 8443,
  "decoy_port": 8444,
  "access_client_id": "00000000-0000-0000-0000-000000000000",
  "access_client_secret": "",
  "config_yml": "./config.yml",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`tunnel_id` 与 `access_client_id` 为全零或虚构测试占位，测试后删除，不提交入库；默认配置不存在时跳过 JSON 层并记 WARN；JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置只访问本机文件，不产生 connector 连接与边缘请求；`config.loaded` 只记主机、前缀、端口、配置路径、日志级别与 `access_client_secret` 是否设置，不打印 Secret 原文。

`selftest.mjs` 的 `stderr` 日志按 D02 第 4 节固定字段输出 JSON Lines，组件固定 `tunnelcheck`，固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`；本卡声明扩展字段 `host`、`path`、`status`、`origin_status`、`reason`、`client_id`（仅 Client ID，不写 Secret）；不新增其他字段。

一条虚构的成功流程日志示例（时间戳与端口为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"tunnelcheck","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: allowed_host=lab.test decoy_host=decoy.lab.test prefix=api/v1 local_port=8443 decoy_port=8444 log_level=INFO json_loaded=true access_client_id_set=true access_client_secret_set=true"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"tunnelcheck","event":"ingress.validated","session_id":"","task_id":"","rc":0,"msg":"ingress rules validated: 3 rules, catch-all last"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"tunnelcheck","event":"access.validated","session_id":"","task_id":"","rc":0,"msg":"access policy validated: Service Auth only, no bypass"}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"tunnelcheck","event":"probe.result","session_id":"","task_id":"","rc":0,"msg":"probe allowed: service token matched ingress","host":"lab.test","path":"/api/v1/probe","status":200,"origin_status":200,"reason":"allowed","client_id":"00000000-0000-0000-0000-000000000000"}
{"ts":"2026-12-23T08:00:00.160Z","level":"INFO","component":"tunnelcheck","event":"probe.result","session_id":"","task_id":"","rc":0,"msg":"probe denied: missing service token","host":"lab.test","path":"/api/v1/probe","status":403,"origin_status":0,"reason":"anonymous","client_id":""}
{"ts":"2026-12-23T08:00:00.170Z","level":"INFO","component":"tunnelcheck","event":"selftest.ok","session_id":"","task_id":"","rc":0,"msg":"offline tunnel and access check passed (no Cloudflare connection)"}
```
条件：仅在已授权隔离靶场运行自检时查看；`stderr` 重定向到仅当前用户可读写文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为自检程序自产记录，不是 Cloudflare 边缘日志或 Access 审计；`msg` 与扩展字段不含 `<ACCESS_CLIENT_SECRET>`、credentials 私钥、查询串与请求体；真实部署的检测以边缘日志、Access 审计与 connector 日志为准（见收尾「对应检测观测」）。

| 退出码 | 短码 | 触发场景（`selftest.mjs` 与校验命令） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`selftest.mjs` 完成模板渲染、ingress/Access 校验与请求矩阵断言并输出 `selftest.ok`；`node --check selftest.mjs` 通过；`cloudflared tunnel ingress validate` 与 `ingress rule` 均通过 |
| 1 | `E_ARG` | 未知参数、缺值或空值；必填 `tunnel_id`/`access_client_id` 缺失、主机或 `<URI_PREFIX>` 格式非法、端口越界或相同、`access_client_secret` 缺失；显式 `--config`/`CSKF_CONFIG`/`--config-yml`/`CSKF_CONFIG_YML` 不存在或指向目录 |
| 2 | `E_INTERNAL` | `main` 兜底未预期异常；`cloudflared` 命令执行失败或边缘不可达（网络/服务类失败不返回 0） |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、空文件、顶层非对象、超 1 MiB（`E_JSON`）；JSON 字段非字符串、模板残留未替换占位符、YAML 子集语法非法、ingress 顺序或规则内容不符、Access 策略含 Bypass 或非 Service Auth 唯一允许、请求矩阵断言失败、credentials 权限非 0600（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件或 `config.yml`/`access-policy.json` 存在但读取权限被拒；credentials 文件属主或权限检查因系统访问被拒；本卡未使用 `E_AUTH` |

构建：`node --check selftest.mjs`（Node.js 20+ ESM 语法检查，不生成编译产物；`config.yml`、`access-policy.json`、`access-request.sh` 为文本模板，无构建步骤；另用 `bash -n access-request.sh` 校验脚本语法）。

校验：`cloudflared tunnel ingress validate --config <CONFIG_YML>` 与 `cloudflared tunnel ingress rule --config <CONFIG_YML> https://<ALLOWED_HOST>/<URI_PREFIX>/probe`（cloudflared 2024.8+；先把 `<CONFIG_YML>`、`<TUNNEL_ID>`、`<ALLOWED_HOST>`、`<DECOY_HOST>`、`<URI_PREFIX>`、`<LOCAL_PORT>`、`<DECOY_PORT>` 替换为自有测试值，期望 `validate` 退出 0、`rule` 输出命中首条 `http://127.0.0.1:<LOCAL_PORT>`）；以及在注入测试 `CSKF_ACCESS_CLIENT_SECRET` 后运行 `node selftest.mjs --selftest`（Node.js 20+，仅本机文件与内存，期望末行 `selftest.ok`、退出码 0，`stderr` 可用 `jq -c .` 校验）。

## 代码单元

四个文件按职责分为 12 段：`config.yml` 1 段、`access-policy.json` 1 段、`access-request.sh` 1 段、`selftest.mjs` 9 段；各段按文件名与段序拼合（去掉每块首行的段标注注释）即得四个同目录文件。下方每个小节依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。

### 1. `config.yml`：隧道标识与有序 ingress 规则

本段给出 `config.yml` 的完整模板：`tunnel` 与 `credentials-file` 指向测试隧道及 0600 凭据；`ingress` 按「受保护服务 → 诱饵服务 → 兜底 404」顺序排列，首条用正则 `^/<URI_PREFIX>(/.*)?$` 限定路径，`originRequest` 关闭对本地 HTTP 后端的 TLS 校验需求并保持 Host 一致。YAML 中尖括号占位符在使用前替换为自有测试值；`selftest.mjs` 会在内存中渲染后再解析。

```yaml
# config.yml 第 1/1 段：cloudflared 隧道标识、凭据路径与有序 ingress 模板
# 仅用于自有 Cloudflare 测试域与隔离靶场；下方 <...> 在使用前替换为自有测试值。
# 顺序不可调整：cloudflared 按自上而下首个匹配规则路由，末条必须为 catch-all。

# 测试隧道 ID，须与 credentials-file 中的 TunnelID 字段一致。
tunnel: <TUNNEL_ID>
# 由 cloudflared tunnel create 生成的凭据文件，权限必须 0600，不提交入库。
credentials-file: /etc/cloudflared/<TUNNEL_ID>.json
# 关闭自动更新，保证靶场中 connector 版本固定。
no-autoupdate: true
# 本地指标端口仅监听回环，不暴露到外部网络。
metrics: 127.0.0.1:49500
# connector 日志级别；详细排障时可临时改为 debug，测试后恢复。
loglevel: info

# 有序 ingress 列表：命中首条即停止匹配，最后一条无 hostname/path 为兜底。
ingress:
  # 首条：受保护主机且路径匹配 ^/<URI_PREFIX>(/.*)?$ 才进入本地 C2 测试服务。
  # <URI_PREFIX> 不带首尾斜杠，例如 api/v1；含 . 时须在正则中转义。
  - hostname: <ALLOWED_HOST>
    path: ^/<URI_PREFIX>(/.*)?$
    service: http://127.0.0.1:<LOCAL_PORT>
    # 回源选项仅约束本地连接，不替代 Zero Trust Access 的访问控制。
    originRequest:
      # 本地回环 HTTP 服务无需 TLS 握手超时；若改 HTTPS 后端须另配 CA。
      connectTimeout: 10s
      # 对本地明文 HTTP 后端不启用上游 TLS 校验绕过。
      noTLSVerify: false
      # 回源 Host 固定为受保护主机，便于源站日志与边缘日志对齐。
      httpHostHeader: <ALLOWED_HOST>

  # 次条：诱饵主机指向独立回环服务，吸收未授权主机的探测流量。
  # 该主机不纳入 Access 应用，否则会在 Access 层被直接拦成 403。
  - hostname: <DECOY_HOST>
    path: ^/.*$
    service: http://127.0.0.1:<DECOY_PORT>
    originRequest:
      connectTimeout: 10s
      noTLSVerify: false

  # 末条 catch-all：未匹配前述规则的主机或路径一律返回 404，不回源。
  # cloudflared tunnel ingress validate 要求该兜底规则存在且位于最后。
  - service: http_status:404
```
条件：见卡头前提；需 cloudflared 2024.8+ 与已创建的测试隧道及 0600 credentials 文件；`<URI_PREFIX>` 不带首尾斜杠；`<DECOY_HOST>` 与 `<ALLOWED_HOST>` 不同且均属自有测试域；本地两个服务只监听 `127.0.0.1`。
检测/噪声：模板本身不产生流量；载入后 connector 建立到 Cloudflare 边缘的持久出站 QUIC/HTTP2 长连接，边缘按 Host 与路径命中相应 ingress 规则；`cloudflared tunnel ingress validate` 与 `ingress rule` 只做本地配置校验，不建立隧道连接。

### 2. `access-policy.json`：Self-hosted 应用与 Service Auth 唯一允许策略

本段给出 Zero Trust Access 的策略声明文件：应用绑定 `https://<ALLOWED_HOST>/<URI_PREFIX>` 且类型为 `self_hosted`，`include` 只含 Service Auth（`sa`）的 `<ACCESS_CLIENT_ID>`，`bypass`/`deny`/`exclude`/`require` 全为空，未命中的请求由 Access 返回 403。`client.headers` 只写 Client ID，Secret 留空并在运行时由 `CSKF_ACCESS_CLIENT_SECRET` 注入；JSON 不支持注释，字段说明见紧邻正文与 `selftest.mjs` 的校验逻辑。

```json
{
  "application": {
    "name": "cskf-lab-tunnel-access",
    "type": "self_hosted",
    "domain": "<ALLOWED_HOST>",
    "path": "/<URI_PREFIX>",
    "session_duration": "1h",
    "cookie_check": true
  },
  "policy": {
    "name": "service-auth-only",
    "decision": "allow",
    "include": [
      { "sa": { "id": "<ACCESS_CLIENT_ID>" } }
    ],
    "require": [],
    "exclude": [],
    "bypass": [],
    "deny": []
  },
  "client": {
    "headers": {
      "CF-Access-Client-Id": "<ACCESS_CLIENT_ID>",
      "CF-Access-Client-Secret": ""
    }
  }
}
```
条件：见卡头前提；在自有 Zero Trust 账号中为 `https://<ALLOWED_HOST>/<URI_PREFIX>` 创建 Self-hosted 应用并按本声明配置唯一 Service Auth 允许策略，不得添加 Bypass；`<ACCESS_CLIENT_SECRET>` 不入本文件。
检测/噪声：文件本身不产生日志；部署到 Zero Trust 账号后，Access 审计记录 Service Token 使用、403 与匿名访问，应用与策略变更出现在账号审计日志中；`<DECOY_HOST>` 不在应用覆盖范围内，访问仍由 ingress 次条处理。

### 3. `access-request.sh`：Service Token 请求与匿名/旁路探测

本段给出本地请求脚本，使用 `CSKF_*` 环境变量注入测试主机、前缀与 Service Token，避免把 `<ACCESS_CLIENT_SECRET>` 写入命令行、脚本或历史记录。脚本依次发起合法 Service Token 请求、匿名请求与受保护路径之外的旁路路径请求，用 `-w` 输出 HTTP 状态码供人工核对；不读取或输出 credentials 文件内容。

```bash
#!/usr/bin/env bash
# access-request.sh 第 1/1 段：Service Token 请求与匿名/旁路路径探测
# 仅用于自有测试域与隔离靶场；占位符经 CSKF_* 环境变量注入，不写真实令牌与域名。
# 依赖 curl 8.x；请求失败由 set -e 暴露，不自动重试以免重复提交业务请求。
set -euo pipefail

# 必填变量在当前会话临时注入；Secret 不设为命令行参数，避免进程列表可见。
: "${CSKF_ACCESS_CLIENT_ID:?set CSKF_ACCESS_CLIENT_ID for the lab}"
: "${CSKF_ACCESS_CLIENT_SECRET:?set CSKF_ACCESS_CLIENT_SECRET for the lab}"
# 主机与前缀可按卡内占位符 <ALLOWED_HOST>、<DECOY_HOST>、<URI_PREFIX> 的测试值设置。
ALLOWED_HOST="${CSKF_ALLOWED_HOST:-lab.test}"
DECOY_HOST="${CSKF_DECOY_HOST:-decoy.lab.test}"
URI_PREFIX="${CSKF_URI_PREFIX:-api/v1}"

# 统一使用 curl -sS -o /dev/null -w 只打印状态码，不回显响应体与请求头。
probe() {
  local label="$1"; shift
  # 打印标签与 HTTP 状态码，便于与边缘日志的 RayID/时间戳对齐。
  printf '%s: ' "$label"
  # "$@" 原样透传 curl 参数；不启用 -L，防止自动跟随跳转遮蔽真实状态。
  curl -sS -o /dev/null -w '%{http_code}\n' "$@"
}

# 1) 合法 Service Token：两枚 CF-Access-* 头由环境变量取值，预期 200。
probe "authorized-probe" \
  -H "CF-Access-Client-Id: ${CSKF_ACCESS_CLIENT_ID}" \
  -H "CF-Access-Client-Secret: ${CSKF_ACCESS_CLIENT_SECRET}" \
  "https://${ALLOWED_HOST}/${URI_PREFIX}/probe"

# 2) 匿名请求：无任何 Access 头，Access 应返回 403 且不回源。
probe "anonymous-probe" "https://${ALLOWED_HOST}/${URI_PREFIX}/probe"

# 3) 旁路路径：带合法 Token 但访问应用路径之外，ingress 兜底应返回 404。
probe "bypass-path" \
  -H "CF-Access-Client-Id: ${CSKF_ACCESS_CLIENT_ID}" \
  -H "CF-Access-Client-Secret: ${CSKF_ACCESS_CLIENT_SECRET}" \
  "https://${ALLOWED_HOST}/admin"

# 4) 诱饵主机：命中 ingress 次条，观察诱饵回环服务的预期 200。
probe "decoy-host" "https://${DECOY_HOST}/${URI_PREFIX}/probe"
```
条件：见卡头前提；仅在已替换占位符的自有测试域执行，当前会话需临时注入两枚 Service Token 与主机变量；`curl` 8.x；不针对非自有域名发起请求。
检测/噪声：产生四条真实边缘 HTTP 请求（授权 200、匿名 403、旁路 404、诱饵 200），对应边缘日志的 `ClientRequestHost`、`ClientRequestPath`、`UserAgent`、`EdgeResponseStatus`、`OriginResponseStatus` 与 Access 审计记录；脚本本身不打印 Secret 值。

### 4. `selftest.mjs` 文件头、D02 常量、受控错误与 JSON Lines 日志

本段是 `selftest.mjs` 的第 1/9 段：声明 Node.js 20+ 仅内置模块依赖、D02 退出码与日志级别、本卡字段默认值与格式正则、`CheckError` 与 `emitLog`。日志按 D02 固定字段写到 `stderr`，扩展字段只接受本卡声明的 `host`/`path`/`status`/`origin_status`/`reason`/`client_id`，绝不输出 `<ACCESS_CLIENT_SECRET>` 或 credentials 内容。

```js
#!/usr/bin/env node
// selftest.mjs 第 1/9 段：文件头、D02 常量、受控错误与 JSON Lines 日志
// 用途：离线校验 config.yml 模板、access-policy.json 策略与请求矩阵；
//       只读取本机文件并在内存中求值，不安装 cloudflared、不连接 Cloudflare。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--config-yml、--access-policy 与 CSKF_* 环境变量。
// 输出：stdout 摘要与 selftest.ok；stderr 为 D02 JSON Lines；退出码 0–4 见 D02 第 5.1 节。
import fs from "node:fs";
import path from "node:path";

// D02 第 5.1 节进程退出码：0 成功、1 参数错误、2 内部/网络错误、3 校验失败、4 权限不足。
const EXIT_OK = 0;
const EXIT_ARG = 1;
const EXIT_INTERNAL = 2;
const EXIT_VERIFY = 3;
const EXIT_PERM = 4;

// D02 第 4.1 节日志级别与阈值；低于阈值的日志不写 stderr。
const LOG_LEVELS = { DEBUG: 0, INFO: 1, WARN: 2, ERROR: 3 };
const LOG_STATE = { threshold: 1, levelName: "INFO" };

// 单文件 1 MiB 上限与隔离靶场默认值；默认值仅用于离线自检，不含真实域名或令牌。
const MAX_FILE_BYTES = 1048576;
const DEFAULT_CONFIG_FILE = "./cskf.json";
const DEFAULT_CONFIG_YML = "./config.yml";
const DEFAULT_ACCESS_POLICY = "./access-policy.json";
const DEFAULT_TUNNEL_ID = "";
const DEFAULT_ALLOWED_HOST = "lab.test";
const DEFAULT_DECOY_HOST = "decoy.lab.test";
const DEFAULT_URI_PREFIX = "api/v1";
const DEFAULT_LOCAL_PORT = 8443;
const DEFAULT_DECOY_PORT = 8444;
const DEFAULT_ACCESS_CLIENT_ID = "";
const DEFAULT_ACCESS_CLIENT_SECRET = "";
const DEFAULT_LOG_LEVEL = "INFO";

// 已知 JSON 字段集合：未知字段只记 WARN 字段名，不打印值。
const KNOWN_CONFIG_FIELDS = new Set([
  "tunnel_id", "allowed_host", "decoy_host", "uri_prefix",
  "local_port", "decoy_port", "access_client_id", "access_client_secret",
  "config_yml", "log_level",
]);

// 格式正则与 D02 的 host/URI/secret 口径对齐；URI_PREFIX 不带首尾斜杠且不含点号。
const HOST_LABEL_RE = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
const URI_PREFIX_RE = /^[A-Za-z0-9_-]+(?:\/[A-Za-z0-9_-]+)*$/;
const TUNNEL_ID_RE = /^[0-9a-f]{32}$/i;
const CLIENT_ID_RE = /^[A-Za-z0-9._~-]{8,256}$/;
const UTF8 = new TextEncoder();

// CheckError：受控错误，携带 D02 退出码、E_* 短码与简短原因，供 main 统一输出 fatal。
class CheckError extends Error {
  constructor(code, short, detail) {
    super(detail);
    this.code = code;
    this.short = short;
    this.detail = detail;
  }
}

// emitLog：按 D02 第 4 节向 stderr 写单行 JSON Lines；低于阈值或写失败不改变退出码。
// extra 仅接受声明的固定可选字段与本卡扩展字段；session_id/task_id 恒空串。
function emitLog(level, event, rc, msg, extra = {}) {
  // 级别低于阈值时直接丢弃，避免 DEBUG 细节淹没关键失败记录
  if ((LOG_LEVELS[level] ?? 3) < LOG_STATE.threshold) return;
  // RFC 3339 UTC 毫秒时间戳，toISOString 固定带 Z 后缀
  const record = {
    ts: new Date().toISOString(),
    level,
    component: "tunnelcheck",
    event,
    session_id: "",
    task_id: "",
    rc,
    msg: String(msg).slice(0, 256),
  };
  // 固定可选字段与扩展字段逐项白名单复制，防止误把整个配置或请求对象写入日志
  if (typeof extra.err === "string" && extra.err.length > 0) record.err = extra.err.slice(0, 256);
  if (typeof extra.host === "string") record.host = extra.host.slice(0, 253);
  if (typeof extra.path === "string") record.path = extra.path.slice(0, 256);
  if (typeof extra.reason === "string") record.reason = extra.reason.slice(0, 64);
  if (typeof extra.client_id === "string") record.client_id = extra.client_id.slice(0, 256);
  if (Number.isInteger(extra.status)) record.status = extra.status;
  if (Number.isInteger(extra.origin_status)) record.origin_status = extra.origin_status;
  try {
    // 单行 JSON + 换行；重定向或管道失败不影响调用方流程与退出码
    process.stderr.write(JSON.stringify(record) + "\n");
  } catch {
    // 写日志失败被忽略，检测以退出码与 stdout 摘要为准
  }
}
```
条件：见卡头前提；本段另需 Node.js 20+ 与可写 `stderr`；默认值只用于回环或隔离靶场，不含真实地址、令牌与密钥。
检测/噪声：只有声明与 `stderr` 日志写出，不产生网络或文件访问；`emitLog` 输出的是自检程序自产记录，`msg` 与扩展字段不含 Secret 原文与 credentials 内容。

### 5. 命令行选项、配置路径与严格 JSON 读取

本段是 `selftest.mjs` 的第 2/9 段：解析 `--selftest`、`--help`、`--config`、`--config-yml`、`--access-policy` 与非敏感字段覆盖（Secret 不设命令行参数）；按 `--config` > `CSKF_CONFIG` > `./cskf.json` 确定配置路径，读取时限制 1 MiB 并区分 `E_ARG`/`E_PERM`/`E_INTERNAL`/`E_JSON`；`parseJsonObject` 拒绝 BOM、非法 UTF-8、空文件、语法错误与顶层非对象。

```js
// selftest.mjs 第 2/9 段：命令行选项、配置路径与严格 JSON 读取
// 命令行值覆盖映射：access_client_secret 不设命令行参数，避免进程列表泄露。
const CLI_VALUE_FLAGS = {
  "--tunnel-id": "tunnel_id",
  "--allowed-host": "allowed_host",
  "--decoy-host": "decoy_host",
  "--uri-prefix": "uri_prefix",
  "--local-port": "local_port",
  "--decoy-port": "decoy_port",
  "--access-client-id": "access_client_id",
  "--config-yml": "config_yml",
  "--log-level": "log_level",
};

// usage：向 stdout 打印自检程序用法与四层配置说明，无输入/返回值。
function usage() {
  process.stdout.write([
    "Cloudflare Tunnel and Access offline self-check (R-C2X-104, Node 20+, offline only)",
    "  --config <file>          JSON config path (CLI > CSKF_CONFIG > ./cskf.json)",
    "  --config-yml <file>      config.yml template path, default ./config.yml",
    "  --access-policy <file>   access-policy.json path, default ./access-policy.json",
    "  --tunnel-id <hex>        32 hex chars tunnel ID (or CSKF_TUNNEL_ID)",
    "  --allowed-host <host>    protected host, default lab.test",
    "  --decoy-host <host>      decoy host, default decoy.lab.test",
    "  --uri-prefix <path>      prefix without leading/trailing slash, default api/v1",
    "  --local-port <uint16>    protected loopback port, default 8443",
    "  --decoy-port <uint16>    decoy loopback port, default 8444",
    "  --access-client-id <id>  Service Auth Client ID (or CSKF_ACCESS_CLIENT_ID)",
    "  --log-level <L>          DEBUG|INFO|WARN|ERROR, default INFO",
    "  --selftest               run offline self-check (default mode)",
    "  --help                   print this message",
    "  secret: inject CSKF_ACCESS_CLIENT_SECRET via environment; never on CLI",
    "",
  ].join("\n"));
}

// parseArgs：顺序扫描 argv，返回选项对象；未知参数、缺值或空值抛 CheckError(E_ARG)。
function parseArgs(argv) {
  const opts = {
    configPath: "", explicitConfig: false,
    configYml: "", accessPolicy: "",
    selftest: false, help: false, values: {},
  };
  // 逐项解析；值选项消费下一个 argv 元素，缺值或空串按参数错误处理
  for (let index = 0; index < argv.length; index++) {
    const arg = argv[index];
    if (arg === "--help") { opts.help = true; return opts; }
    if (arg === "--selftest") { opts.selftest = true; continue; }
    if (arg === "--config" || arg === "--config-yml" || arg === "--access-policy") {
      if (index + 1 >= argv.length || argv[index + 1] === "") {
        throw new CheckError(EXIT_ARG, "E_ARG", `${arg} requires a non-empty path`);
      }
      const value = argv[++index];
      if (arg === "--config") { opts.configPath = value; opts.explicitConfig = true; }
      else if (arg === "--config-yml") opts.configYml = value;
      else opts.accessPolicy = value;
      continue;
    }
    if (Object.hasOwn(CLI_VALUE_FLAGS, arg)) {
      // 空串不被接受，避免把缺值误当作覆盖为空字符串
      if (index + 1 >= argv.length || argv[index + 1] === "") {
        throw new CheckError(EXIT_ARG, "E_ARG", `${arg} requires a non-empty value`);
      }
      opts.values[CLI_VALUE_FLAGS[arg]] = argv[++index];
      continue;
    }
    throw new CheckError(EXIT_ARG, "E_ARG", `unknown argument: ${arg}`);
  }
  return opts;
}

// resolveConfigPath：按 --config > CSKF_CONFIG > 默认 ./cskf.json 返回 {path, explicit}。
// 命令行或非空环境变量均视为显式指定，缺失时不能静默回退；空环境变量按未设置处理。
function resolveConfigPath(opts) {
  if (opts.configPath) return { path: opts.configPath, explicit: true };
  const envPath = process.env.CSKF_CONFIG || "";
  if (envPath) return { path: envPath, explicit: true };
  return { path: DEFAULT_CONFIG_FILE, explicit: false };
}

// readTextFile：读取 UTF-8 文本并限制 1 MiB；返回字符串、null（默认缺失）或抛 CheckError。
// 显式路径缺失/目录归 E_ARG(1)，权限拒绝归 E_PERM(4)，其他 I/O 失败归 E_INTERNAL(2)，超限归 E_JSON(3)。
function readTextFile(filePath, explicit) {
  let stat;
  try {
    stat = fs.statSync(filePath);
  } catch (err) {
    const code = err && err.code ? err.code : "UNKNOWN";
    if (code === "ENOENT" || code === "ENOTDIR") {
      if (explicit) throw new CheckError(EXIT_ARG, "E_ARG", "explicit file path not found");
      return null;
    }
    if (code === "EACCES" || code === "EPERM") {
      throw new CheckError(EXIT_PERM, "E_PERM", "file read denied");
    }
    throw new CheckError(EXIT_INTERNAL, "E_INTERNAL", `file stat failed: ${code}`);
  }
  if (stat.isDirectory()) {
    if (explicit) throw new CheckError(EXIT_ARG, "E_ARG", "explicit file path is a directory");
    return null;
  }
  // 读取前用文件大小拒绝超限，避免分配超大缓冲
  if (stat.size > MAX_FILE_BYTES) {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "file exceeds 1 MiB");
  }
  let raw;
  try {
    raw = fs.readFileSync(filePath);
  } catch (err) {
    const code = err && err.code ? err.code : "UNKNOWN";
    if (code === "EACCES" || code === "EPERM") {
      throw new CheckError(EXIT_PERM, "E_PERM", "file read denied");
    }
    if (code === "ENOENT" && !explicit) return null;
    if (code === "ENOENT") throw new CheckError(EXIT_ARG, "E_ARG", "explicit file path not found");
    throw new CheckError(EXIT_INTERNAL, "E_INTERNAL", `file read failed: ${code}`);
  }
  if (raw.length > MAX_FILE_BYTES) {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "file exceeds 1 MiB");
  }
  return parseUtf8Text(raw);
}

// parseUtf8Text：拒绝 BOM、非法 UTF-8 与空文本，返回解码后的字符串；失败归 E_JSON(3)。
function parseUtf8Text(raw) {
  if (raw.length >= 3 && raw[0] === 0xef && raw[1] === 0xbb && raw[2] === 0xbf) {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "file contains UTF-8 BOM");
  }
  let text;
  try {
    // fatal: true 让非法 UTF-8 字节序列抛错，而不是替换为 U+FFFD
    text = new TextDecoder("utf-8", { fatal: true }).decode(raw);
  } catch {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "file is not valid UTF-8");
  }
  if (text.trim() === "") throw new CheckError(EXIT_VERIFY, "E_JSON", "file is empty");
  return text;
}

// parseJsonObject：解析严格 JSON 对象；语法错误或顶层非对象归 E_JSON(3)。
function parseJsonObject(text) {
  let obj;
  try {
    obj = JSON.parse(text);
  } catch {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "config JSON syntax invalid");
  }
  // 顶层必须是对象；数组、null 与标量都不满足字段合并前置条件
  if (obj === null || typeof obj !== "object" || Array.isArray(obj)) {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "config top level is not an object");
  }
  return obj;
}

// envLookup：读取 CSKF_<字段名大写> 环境变量；空串与未设置都返回 null，让下层配置继续生效。
function envLookup(fieldName, environ = process.env) {
  const value = environ[`CSKF_${fieldName.toUpperCase()}`];
  return value === undefined || value === "" ? null : value;
}
```
条件：见卡头前提；本段只读 argv、进程环境与本机文件，不写文件、不联网；`--config-yml` 与 `--access-policy` 为显式路径，缺失按 `E_ARG` 退出 1。
检测/噪声：读取配置与模板可能产生本机文件读取审计；错误消息只含短码与字段/文件状态，不打印配置正文、模板内容或 Secret。

### 6. 四层配置合并与字段校验

本段是 `selftest.mjs` 的第 3/9 段：按 D02 第 3.2 节实现「命令行 > `CSKF_*` > JSON 字段 > 默认值」合并，端口类字段以十进制无符号整数解析并校验 1–65535；`validateConfigValues` 核对隧道 ID、两个主机、前缀、端口与 Service Auth Client ID，并确认 `<ACCESS_CLIENT_SECRET>` 已由环境变量注入；`loadRuntimeConfig` 设置日志阈值并输出不含 Secret 的 `config.loaded`。

```js
// selftest.mjs 第 3/9 段：四层配置合并、字段校验与运行配置加载
// isValidHostname：检查小写域名；拒绝大写、端口、路径、空标签与超长域名。
function isValidHostname(host) {
  if (typeof host !== "string" || host.length < 1 || host.length > 253) return false;
  if (host !== host.toLowerCase()) return false;
  for (const label of host.split(".")) {
    if (!HOST_LABEL_RE.test(label)) return false;
  }
  return true;
}

// mergeStringField：按四层优先级取字符串字段；JSON 字段非字符串抛 E_VERIFY(3)。
function mergeStringField(fieldName, cliValues, jsonObj, defaultValue, environ = process.env) {
  // 命令行值最高优先，解析阶段已拒绝空串
  if (Object.hasOwn(cliValues, fieldName)) return cliValues[fieldName];
  // 其次是非空环境变量；空值与未设置等价
  const envValue = envLookup(fieldName, environ);
  if (envValue !== null) return envValue;
  // 再次是 JSON 字段；类型必须是字符串，其余类型按 E_VERIFY 拒绝
  if (Object.hasOwn(jsonObj, fieldName)) {
    const jsonValue = jsonObj[fieldName];
    if (typeof jsonValue !== "string") {
      throw new CheckError(EXIT_VERIFY, "E_VERIFY", `config field ${fieldName} must be a string`);
    }
    return jsonValue;
  }
  return defaultValue;
}

// mergePortField：按四层优先级取端口字段；JSON 字段须为整数，环境变量与命令行按十进制解析。
function mergePortField(fieldName, cliValues, jsonObj, defaultValue, environ = process.env) {
  let raw;
  if (Object.hasOwn(cliValues, fieldName)) raw = cliValues[fieldName];
  else {
    const envValue = envLookup(fieldName, environ);
    raw = envValue !== null ? envValue : (Object.hasOwn(jsonObj, fieldName) ? jsonObj[fieldName] : defaultValue);
  }
  // 只用严格十进制字符串表示端口，拒绝浮点、空格、负号与布尔值
  if (typeof raw === "number" && Number.isInteger(raw)) return raw;
  if (typeof raw === "string" && /^[0-9]+$/.test(raw)) return Number(raw);
  throw new CheckError(EXIT_VERIFY, "E_VERIFY", `config field ${fieldName} must be an integer`);
}

// validateConfigValues：校验合并后的字段并返回规范化配置；任一不合法抛 CheckError(E_ARG)。
function validateConfigValues(values) {
  // 隧道 ID 为 32 位十六进制，必须与 credentials 的 TunnelID 一致
  if (!TUNNEL_ID_RE.test(values.tunnel_id)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "tunnel_id must be 32 hex chars");
  }
  if (!isValidHostname(values.allowed_host)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "allowed_host must be a lowercase hostname");
  }
  if (!isValidHostname(values.decoy_host)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "decoy_host must be a lowercase hostname");
  }
  if (values.allowed_host === values.decoy_host) {
    throw new CheckError(EXIT_ARG, "E_ARG", "decoy_host must differ from allowed_host");
  }
  // URI_PREFIX 不带首尾斜杠且不含点号，避免正则通配符与兄弟前缀误放行
  if (typeof values.uri_prefix !== "string" || values.uri_prefix.length > 256 ||
      !URI_PREFIX_RE.test(values.uri_prefix)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "uri_prefix must be slash-free at both ends and regex-safe");
  }
  for (const name of ["local_port", "decoy_port"]) {
    const port = values[name];
    if (!Number.isInteger(port) || port < 1 || port > 65535) {
      throw new CheckError(EXIT_ARG, "E_ARG", `${name} must be 1..65535`);
    }
  }
  if (values.local_port === values.decoy_port) {
    throw new CheckError(EXIT_ARG, "E_ARG", "local_port and decoy_port must differ");
  }
  // Service Auth Client ID 为非空安全字符串，Secret 仅校验是否注入，不打印值
  if (!CLIENT_ID_RE.test(values.access_client_id)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "access_client_id must be 8..256 safe chars");
  }
  if (typeof values.access_client_secret !== "string" ||
      values.access_client_secret.length < 8 || values.access_client_secret.length > 256) {
    throw new CheckError(EXIT_ARG, "E_ARG", "inject CSKF_ACCESS_CLIENT_SECRET (8..256 chars)");
  }
  if (values.log_level !== undefined && !Object.hasOwn(LOG_LEVELS, values.log_level)) {
    throw new CheckError(EXIT_ARG, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
  }
  return values;
}

// loadRuntimeConfig：完成 D02 配置加载与合并，返回校验后的 Config 对象；
// 失败分支由 readTextFile/parseJsonObject/merge*/validateConfigValues 抛出，main 统一转退出码。
function loadRuntimeConfig(opts) {
  // 先确定路径并读取文件层；默认配置缺失时返回 null 并跳过 JSON
  const resolved = resolveConfigPath(opts);
  const raw = readTextFile(resolved.path, resolved.explicit);
  const jsonLoaded = raw !== null;
  const jsonObj = raw !== null ? parseJsonObject(raw) : {};
  // 逐字段按四层优先级合并；未设置的隧道 ID 与 Client ID 空串会在校验阶段被拒绝
  const merged = {
    tunnel_id: mergeStringField("tunnel_id", opts.values, jsonObj, DEFAULT_TUNNEL_ID),
    allowed_host: mergeStringField("allowed_host", opts.values, jsonObj, DEFAULT_ALLOWED_HOST),
    decoy_host: mergeStringField("decoy_host", opts.values, jsonObj, DEFAULT_DECOY_HOST),
    uri_prefix: mergeStringField("uri_prefix", opts.values, jsonObj, DEFAULT_URI_PREFIX),
    local_port: mergePortField("local_port", opts.values, jsonObj, DEFAULT_LOCAL_PORT),
    decoy_port: mergePortField("decoy_port", opts.values, jsonObj, DEFAULT_DECOY_PORT),
    access_client_id: mergeStringField("access_client_id", opts.values, jsonObj, DEFAULT_ACCESS_CLIENT_ID),
    access_client_secret: mergeStringField("access_client_secret", {}, jsonObj, DEFAULT_ACCESS_CLIENT_SECRET),
    config_yml: opts.configYml || mergeStringField("config_yml", opts.values, jsonObj, DEFAULT_CONFIG_YML),
    log_level: mergeStringField("log_level", opts.values, jsonObj, DEFAULT_LOG_LEVEL),
  };
  // 校验通过后才设置日志阈值，使配置阶段的错误日志按默认 INFO 过滤
  const cfg = validateConfigValues(merged);
  LOG_STATE.threshold = LOG_LEVELS[cfg.log_level];
  LOG_STATE.levelName = cfg.log_level;
  // 未知字段只记字段名，便于发现拼写错误且不打印可能误放的敏感值
  for (const key of Object.keys(jsonObj).sort()) {
    if (!KNOWN_CONFIG_FIELDS.has(key)) {
      emitLog("WARN", "config.unknown_field", EXIT_OK, `unknown config field ignored: ${key}`);
    }
  }
  if (!jsonLoaded) {
    emitLog("WARN", "config.default_missing", EXIT_OK,
      "default config missing; defaults and environment used");
  }
  // 摘要只打印非敏感字段与 Secret 是否设置，绝不打印 Secret 值
  emitLog("INFO", "config.loaded", EXIT_OK,
    `config loaded: allowed_host=${cfg.allowed_host} decoy_host=${cfg.decoy_host} ` +
    `prefix=${cfg.uri_prefix} local_port=${cfg.local_port} decoy_port=${cfg.decoy_port} ` +
    `config_yml=${cfg.config_yml} log_level=${cfg.log_level} json_loaded=${jsonLoaded} ` +
    `access_client_id_set=${cfg.access_client_id.length > 0} ` +
    `access_client_secret_set=${cfg.access_client_secret.length > 0}`);
  return cfg;
}
```
条件：见卡头前提；配置只从本地文件、进程环境与 argv 读取，不写回配置；`access_client_secret` 为空或长度不足时退出 1，运行前须在当前会话注入测试值。
检测/噪声：本段只读环境与内存对象并写 `stderr` JSON Lines；`config.unknown_field` 只含字段名，`config.loaded` 不含 Secret 值；不产生网络流量、监听端口或文件修改。

### 7. `config.yml` 模板渲染与最小 YAML 子集解析

本段是 `selftest.mjs` 的第 4/9 段：`renderTemplate` 只用 D02 合并后的配置值替换模板中的六类占位符，并拒绝残留 `<...>`；`parseIngressYaml` 以行级子集解析 `config.yml`（顶层标量、缩进 2 的 `- key: value` 规则、缩进 4 的规则字段、缩进 6 的 `originRequest` 字段），拒绝制表符、重复键、内联集合与不支持的缩进，避免引入外部 YAML 依赖。

```js
// selftest.mjs 第 4/9 段：config.yml 模板渲染与最小 YAML 子集解析
// renderTemplate：用合并后的配置值替换模板占位符；残留 <...> 或空替换值抛 E_VERIFY(3)。
function renderTemplate(text, cfg) {
  // 只映射 config.yml 实际出现的六类占位符，不触碰未知尖括号内容以外的文本
  const replacements = new Map([
    ["<TUNNEL_ID>", cfg.tunnel_id],
    ["<ALLOWED_HOST>", cfg.allowed_host],
    ["<DECOY_HOST>", cfg.decoy_host],
    ["<URI_PREFIX>", cfg.uri_prefix],
    ["<LOCAL_PORT>", String(cfg.local_port)],
    ["<DECOY_PORT>", String(cfg.decoy_port)],
  ]);
  let out = text;
  for (const [token, value] of replacements) {
    // 空值不允许替换，防止生成语义错误的规则
    if (value === "") throw new CheckError(EXIT_VERIFY, "E_VERIFY", `empty value for ${token}`);
    out = out.split(token).join(value);
  }
  // 残留 <UPPER_CASE> 说明模板仍有未替换占位符，交给 cloudflared 会误判为主机名
  const leftover = /<[A-Z][A-Z0-9_]*>/.exec(out);
  if (leftover) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", `unreplaced template token: ${leftover[0]}`);
  }
  return out;
}

// stripYamlScalar：去掉 YAML 标量两端的引号并拒绝内联集合；输入为冒号后的原始文本。
function stripYamlScalar(raw, lineNo) {
  const value = raw.trim();
  // 本卡模板只使用标量，内联 {} / [] 均不在支持子集内
  if (value.startsWith("{") || value.startsWith("[")) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${lineNo}: inline collections unsupported`);
  }
  // 双引号与单引号需成对出现，内部不允许同类引号残留
  if ((value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))) {
    return value.slice(1, -1);
  }
  if (value.includes('"') || value.includes("'")) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${lineNo}: malformed quotes`);
  }
  return value;
}

// parseIngressYaml：解析 config.yml 的缩进子集；返回 {scalars, ingress}。
// 失败分支：缩进非法、缺少冒号、制表符、重复键或集合语法不支持均抛 E_VERIFY(3)。
function parseIngressYaml(text) {
  const doc = { scalars: {}, ingress: [] };
  let current = null;
  let originMode = false;
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i];
    // YAML 不允许用制表符缩进，直接拒绝以免空格/制表混用造成层级歧义
    if (raw.includes("\t")) {
      throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: tab indentation forbidden`);
    }
    // 本卡模板的键值不含 #，按行去掉注释并跳过空行
    const noComment = raw.replace(/#.*$/, "");
    if (noComment.trim() === "") continue;
    const match = /^(\s*)(-\s+)?([A-Za-z0-9_-]+)\s*:\s*(.*)$/.exec(noComment);
    if (!match) {
      throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: unsupported syntax`);
    }
    const indent = match[1].length;
    const dash = Boolean(match[2]);
    const key = match[3];
    const value = stripYamlScalar(match[4], i + 1);
    if (indent === 0) {
      // 顶层：只接受标量键与 ingress 列表入口
      if (dash) throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: unexpected list item`);
      if (key === "ingress") {
        if (value !== "") throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: ingress must be a list`);
        current = null; originMode = false;
        continue;
      }
      if (Object.hasOwn(doc.scalars, key)) {
        throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: duplicate key ${key}`);
      }
      doc.scalars[key] = value;
      current = null; originMode = false;
    } else if (indent === 2) {
      // 规则项：带 "-" 时新建规则对象，后续同缩进字段写入当前规则
      if (dash) {
        current = {};
        doc.ingress.push(current);
      }
      if (!current) throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: rule field without item`);
      if (key === "originRequest" && value === "") { originMode = true; continue; }
      if (Object.hasOwn(current, key)) {
        throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: duplicate rule key ${key}`);
      }
      current[key] = value;
      originMode = false;
    } else if (indent === 4) {
      // 规则字段或 originRequest 入口；只有 originRequest 允许其下再缩进
      if (!current) throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: orphan field`);
      if (key === "originRequest" && value === "") { originMode = true; continue; }
      if (Object.hasOwn(current, key)) {
        throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: duplicate rule key ${key}`);
      }
      current[key] = value;
      originMode = false;
    } else if (indent === 6) {
      // originRequest 子字段，必须位于 originRequest: 块内
      if (!current || !originMode) {
        throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: unexpected nested field`);
      }
      current.originRequest = current.originRequest || {};
      if (Object.hasOwn(current.originRequest, key)) {
        throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: duplicate originRequest key ${key}`);
      }
      current.originRequest[key] = value;
    } else {
      throw new CheckError(EXIT_VERIFY, "E_VERIFY", `yaml line ${i + 1}: unsupported indentation ${indent}`);
    }
  }
  return doc;
}
```
条件：见卡头前提；本段只读文本并在内存中解析，不需要 `js-yaml` 等外部包；`config.yml` 模板须遵循卡内的缩进与标量子集。
检测/噪声：无独立网络或文件行为，随主流程（离线自检）触发；渲染后的配置只留在内存中，不写回磁盘，不打印 credentials 内容。

### 8. ingress 规则校验、凭据权限与路由匹配

本段是 `selftest.mjs` 的第 5/9 段：`checkCredentialsPermissions` 在 Linux 上核对 `/etc/cloudflared/<TUNNEL_ID>.json` 的 0600 权限（离线无凭据时记 WARN 而不阻断模板校验）；`validateIngress` 断言 `tunnel`、`credentials-file` 与三条规则的精确顺序、正则和兜底 404；`matchIngress` 按首个匹配规则返回目标服务或 404，复现 cloudflared 的路由语义。

```js
// selftest.mjs 第 5/9 段：凭据权限、ingress 配置校验与规则匹配
// checkCredentialsPermissions：在 Linux 上核对 credentials 文件权限必须为 0600；返回布尔值。
// 离线靶场允许文件不存在（记 WARN）；权限不符或读取被拒归 E_VERIFY(3)/E_PERM(4)。
function checkCredentialsPermissions(cfg) {
  const credPath = `/etc/cloudflared/${cfg.tunnel_id}.json`;
  // Node 在 Windows 上无 POSIX 权限位，离线自检只记 WARN，不误判通过
  if (process.platform !== "linux") {
    emitLog("WARN", "credentials.skipped", EXIT_OK, "credentials mode check requires linux");
    return false;
  }
  let stat;
  try {
    stat = fs.statSync(credPath);
  } catch (err) {
    const code = err && err.code ? err.code : "UNKNOWN";
    if (code === "ENOENT") {
      // 模板校验阶段没有真实凭据属预期，仅提示部署前须创建 0600 凭据
      emitLog("WARN", "credentials.missing", EXIT_OK, "credentials file absent in offline check");
      return false;
    }
    if (code === "EACCES" || code === "EPERM") {
      throw new CheckError(EXIT_PERM, "E_PERM", "credentials stat denied");
    }
    throw new CheckError(EXIT_INTERNAL, "E_INTERNAL", `credentials stat failed: ${code}`);
  }
  if (stat.isDirectory()) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "credentials path is a directory");
  }
  const mode = stat.mode & 0o777;
  if (mode !== 0o600) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", `credentials mode must be 0600, got ${mode.toString(8)}`);
  }
  emitLog("INFO", "credentials.mode_ok", EXIT_OK, "credentials mode is 0600");
  return true;
}

// validateIngress：断言 config.yml 的标量、三条规则的顺序与内容；失败抛 E_VERIFY(3)。
// 成功返回渲染后的规则数组，供 matchIngress 做请求矩阵求值。
function validateIngress(doc, cfg) {
  // 隧道 ID 与凭据路径必须与合并配置一致；凭据路径固定为 /etc/cloudflared/<TUNNEL_ID>.json
  const expectedCred = `/etc/cloudflared/${cfg.tunnel_id}.json`;
  if (doc.scalars.tunnel !== cfg.tunnel_id) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "config.yml tunnel does not match tunnel_id");
  }
  if (doc.scalars["credentials-file"] !== expectedCred) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "config.yml credentials-file mismatch");
  }
  const rules = doc.ingress;
  if (rules.length !== 3) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", `expected 3 ingress rules, got ${rules.length}`);
  }
  // 首条：受保护主机 + 严格路径正则 + 本地回环服务
  const first = rules[0];
  const expectedPath = `^/${cfg.uri_prefix}(/.*)?$`;
  const expectedService = `http://127.0.0.1:${cfg.local_port}`;
  if (first.hostname !== cfg.allowed_host || first.path !== expectedPath ||
      first.service !== expectedService) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "first ingress rule does not match protected service");
  }
  // 次条：诱饵主机 + 通配路径 + 独立本地回环服务
  const second = rules[1];
  const expectedDecoy = `http://127.0.0.1:${cfg.decoy_port}`;
  if (second.hostname !== cfg.decoy_host || second.path !== "^/.*$" ||
      second.service !== expectedDecoy) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "second ingress rule does not match decoy service");
  }
  // 末条：无 hostname/path 的 catch-all，返回 http_status:404
  const last = rules[2];
  if (last.hostname !== undefined || last.path !== undefined ||
      last.service !== "http_status:404") {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "last ingress rule must be catch-all http_status:404");
  }
  emitLog("INFO", "ingress.validated", EXIT_OK, "ingress rules validated: 3 rules, catch-all last");
  return rules;
}

// matchIngress：按自上而下首个匹配规则求值；输入规则数组、主机与 pathname。
// 返回 {index, service, status}；http_status:404 映射为 status=404，其余服务映射为 200。
function matchIngress(rules, host, pathname) {
  for (let index = 0; index < rules.length; index++) {
    const rule = rules[index];
    // hostname 存在时必须严格相等；省略 hostname 表示匹配所有主机
    if (rule.hostname !== undefined && host !== rule.hostname) continue;
    // path 存在时用渲染后的正则匹配 pathname，锚点 ^ 与 $ 防止兄弟前缀误命中
    if (rule.path !== undefined) {
      let re;
      try {
        re = new RegExp(rule.path);
      } catch {
        throw new CheckError(EXIT_VERIFY, "E_VERIFY", `invalid ingress path regex: ${rule.path}`);
      }
      if (!re.test(pathname)) continue;
    }
    // 首个匹配规则直接返回，不继续检查后续规则
    return {
      index,
      service: rule.service,
      status: rule.service === "http_status:404" ? 404 : 200,
    };
  }
  // validateIngress 已保证存在 catch-all，理论上不会走到这里
  return { index: -1, service: "", status: 404 };
}
```
条件：见卡头前提；凭据权限检查面向 Linux x64 connector；`matchIngress` 只复现 `hostname` 与 `path` 的匹配语义，不模拟 `originRequest` 的 TLS 或超时行为。
检测/噪声：`credentials.mode_ok` 与 `ingress.validated` 为自检程序自产记录；不读取 credentials 文件的密钥字段，不建立到边缘的连接；权限非 0600 时 `E_VERIFY` 阻断后续矩阵求值。

### 9. `access-policy.json` 校验与无 Bypass 断言

本段是 `selftest.mjs` 的第 6/9 段：`validateAccessPolicy` 解析策略声明并断言 Self-hosted 应用覆盖 `https://<ALLOWED_HOST>/<URI_PREFIX>`、策略只含 Service Auth 的 `<ACCESS_CLIENT_ID>`、`bypass`/`deny`/`exclude`/`require` 全空，且文件中不存放 `<ACCESS_CLIENT_SECRET>`。任何一项不符都按 `E_VERIFY`（退出 3）拒绝，避免带 Bypass 的策略被误认为受保护。

```js
// selftest.mjs 第 6/9 段：Access 应用与 Service Auth 策略校验
// validateAccessPolicy：解析策略文本并断言最小权限口径；返回规范化对象或抛 CheckError。
// 失败分支：JSON 语法错误归 E_JSON(3)；应用范围或策略内容不符、存在 Bypass 归 E_VERIFY(3)。
function validateAccessPolicy(text, cfg) {
  let policy;
  try {
    policy = JSON.parse(text);
  } catch {
    throw new CheckError(EXIT_VERIFY, "E_JSON", "access policy JSON syntax invalid");
  }
  // 顶层必须是对象，且包含 application/policy/client 三个块
  if (!policy || typeof policy !== "object" || Array.isArray(policy) ||
      !policy.application || !policy.policy || !policy.client) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "access policy missing required blocks");
  }
  const app = policy.application;
  const expectedPath = `/${cfg.uri_prefix}`;
  // Self-hosted 应用须覆盖 https://<ALLOWED_HOST>/<URI_PREFIX>；诱饵主机不在覆盖范围内
  if (app.type !== "self_hosted" || app.domain !== cfg.allowed_host || app.path !== expectedPath) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "access application domain or path mismatch");
  }
  if (app.domain === cfg.decoy_host) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "access application must not cover decoy host");
  }
  const rule = policy.policy;
  // 唯一 allow 策略：include 只有一项 Service Auth（sa）且 ID 等于配置值
  if (rule.decision !== "allow" || !Array.isArray(rule.include) || rule.include.length !== 1 ||
      !rule.include[0] || !rule.include[0].sa || rule.include[0].sa.id !== cfg.access_client_id) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", "policy must allow only Service Auth client id");
  }
  // 显式拒绝任何 Bypass；其余规则块也必须为空，保证匿名访问返回 403
  for (const key of ["bypass", "deny", "exclude", "require"]) {
    if (!Array.isArray(rule[key])) {
      throw new CheckError(EXIT_VERIFY, "E_VERIFY", `policy.${key} must be an array`);
    }
    if (rule[key].length > 0) {
      throw new CheckError(EXIT_VERIFY, "E_VERIFY", `policy.${key} must be empty; no bypass allowed`);
    }
  }
  // 客户端头只固定 Client ID；Secret 留空表示由 CSKF_ACCESS_CLIENT_SECRET 运行时注入
  const headers = policy.client.headers;
  if (!headers || headers["CF-Access-Client-Id"] !== cfg.access_client_id ||
      headers["CF-Access-Client-Secret"] !== "") {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY",
      "client headers must carry Client Id only and leave Secret empty");
  }
  emitLog("INFO", "access.validated", EXIT_OK,
    "access policy validated: Service Auth only, no bypass");
  return {
    domain: app.domain,
    path: app.path,
    clientId: cfg.access_client_id,
  };
}
```
条件：见卡头前提；本段只读策略文本并在内存中求值，不调用 Cloudflare API、不修改 Zero Trust 账号配置；`policy.include[0].sa.id` 对应控制台中的 Service Auth 规则。
检测/噪声：无独立网络行为；`access.validated` 为自检程序自产记录；策略含 Bypass 或非 Service Auth 允许项时以 `E_VERIFY` 阻断并输出 `fatal`，不打印任何 Secret 值。

### 10. 请求矩阵求值、断言与脱敏日志

本段是 `selftest.mjs` 的第 7/9 段：`inAccessScope` 按主机与路径边界判定是否进入 Access 应用，`evaluateRequest` 先执行 Access 的 Service Token 校验、再按 ingress 规则路由；`runProbeMatrix` 对授权探针、匿名、错误 Secret、旁路路径、兄弟前缀、诱饵主机与未知主机七个场景逐项断言，并输出不含 Secret 的 `probe.result` 日志。

```js
// selftest.mjs 第 7/9 段：Access 前置求值、ingress 路由与请求矩阵
// check：自检断言，失败抛 CheckError(E_VERIFY)，不依赖可被运行参数移除的 assert。
function check(condition, detail) {
  if (!condition) {
    throw new CheckError(EXIT_VERIFY, "E_VERIFY", `self-check assertion failed: ${detail}`);
  }
}

// inAccessScope：按 host 严格相等与路径边界判断请求是否落入 Access 应用。
// 路径边界用 exact 或 prefix + "/"，避免 /api/v10/probe 落入 /api/v1 应用。
function inAccessScope(access, host, pathname) {
  if (host !== access.domain) return false;
  return pathname === access.path || pathname.startsWith(`${access.path}/`);
}

// evaluateRequest：模拟「Access 前置 → ingress 路由」；返回状态、目标服务与拒绝原因。
// 输入 access/rules/cfg 与 spec{host,path,clientId,clientSecret}；不发起任何网络连接。
function evaluateRequest(access, rules, cfg, spec) {
  const clientId = spec.clientId || "";
  const clientSecret = spec.clientSecret || "";
  // Access 作用域内：必须同时携带正确的 Client ID 与 Secret，否则 403 且不回源
  if (inAccessScope(access, spec.host, spec.path)) {
    if (clientId !== cfg.access_client_id || clientSecret !== cfg.access_client_secret) {
      return {
        access_status: 403, edge_status: 403, origin_status: 0,
        service: "", reason: clientId === "" ? "anonymous" : "token_invalid", client_id: clientId,
      };
    }
  }
  // Access 通过或不在作用域内，再交给 ingress 自上而下匹配
  const route = matchIngress(rules, spec.host, spec.path);
  // 兜底 http_status:404：边缘直接返回 404，不产生回环服务访问
  if (route.service === "http_status:404") {
    return {
      access_status: 0, edge_status: 404, origin_status: 0,
      service: "http_status:404", reason: "ingress_catch_all", client_id: clientId,
    };
  }
  // 命中本地回环服务；按端口区分受保护服务与诱饵服务
  const isDecoy = route.service === `http://127.0.0.1:${cfg.decoy_port}`;
  return {
    access_status: 0, edge_status: 200, origin_status: 200,
    service: isDecoy ? "decoy" : "protected",
    reason: isDecoy ? "decoy_host" : "allowed",
    client_id: clientId,
  };
}

// runProbeMatrix：逐场景断言 Access 与 ingress 的组合结果，并写脱敏 probe.result 日志。
// 返回统计对象供 stdout 摘要；任一断言失败抛 E_VERIFY(3)。
function runProbeMatrix(access, rules, cfg) {
  const prefix = `/${cfg.uri_prefix}`;
  const token = { clientId: cfg.access_client_id, clientSecret: cfg.access_client_secret };
  const cases = [
    { name: "authorized-probe", host: cfg.allowed_host, path: `${prefix}/probe`,
      ...token, edge: 200, origin: 200, service: "protected", reason: "allowed" },
    { name: "anonymous-probe", host: cfg.allowed_host, path: `${prefix}/probe`,
      edge: 403, origin: 0, service: "", reason: "anonymous" },
    { name: "wrong-secret", host: cfg.allowed_host, path: `${prefix}/probe`,
      clientId: cfg.access_client_id, clientSecret: "invalid-lab-secret",
      edge: 403, origin: 0, service: "", reason: "token_invalid" },
    { name: "bypass-path", host: cfg.allowed_host, path: "/admin",
      ...token, edge: 404, origin: 0, service: "http_status:404", reason: "ingress_catch_all" },
    { name: "sibling-prefix", host: cfg.allowed_host, path: `${prefix}x/probe`,
      ...token, edge: 404, origin: 0, service: "http_status:404", reason: "ingress_catch_all" },
    { name: "decoy-host", host: cfg.decoy_host, path: `${prefix}/probe`,
      edge: 200, origin: 200, service: "decoy", reason: "decoy_host" },
    { name: "unknown-host", host: "unlisted.lab.test", path: `${prefix}/probe`,
      ...token, edge: 404, origin: 0, service: "http_status:404", reason: "ingress_catch_all" },
  ];
  const stats = { allowed: 0, denied_access: 0, denied_ingress: 0, decoy: 0 };
  for (const item of cases) {
    // 逐个场景求值，绝不把 clientSecret 传入日志函数
    const result = evaluateRequest(access, rules, cfg, item);
    check(result.edge_status === item.edge,
      `${item.name}: expected edge ${item.edge}, got ${result.edge_status}`);
    check(result.origin_status === item.origin,
      `${item.name}: expected origin ${item.origin}, got ${result.origin_status}`);
    check(result.service === item.service && result.reason === item.reason,
      `${item.name}: service or reason mismatch`);
    // 按结果分类计数，日志只记 Client ID 与原因，不记 Secret 与请求体
    if (result.reason === "allowed") stats.allowed++;
    else if (result.edge_status === 403) stats.denied_access++;
    else if (result.reason === "decoy_host") stats.decoy++;
    else stats.denied_ingress++;
    emitLog("INFO", "probe.result", EXIT_OK,
      `probe ${result.reason}: edge=${result.edge_status} origin=${result.origin_status}`, {
        host: item.host,
        path: item.path,
        status: result.edge_status,
        origin_status: result.origin_status,
        reason: result.reason,
        client_id: result.client_id,
      });
  }
  return stats;
}
```
条件：见卡头前提；本段全部在内存中求值，不访问 `<ALLOWED_HOST>`/`<DECOY_HOST>` 与本地回环端口；请求矩阵的预期状态码对应卡内三层口径（Access 403、ingress 404、诱饵 200、授权 200）。
检测/噪声：`probe.result` 为自检程序自产记录，`status` 对应边缘响应状态、`origin_status` 对应是否回源（0 表示无源站请求）；日志不含 Secret 原文，真实部署以边缘日志与 Access 审计为准。

### 11. 离线自检主流程与摘要输出

本段是 `selftest.mjs` 的第 8/9 段：`runSelftest` 依次读取并渲染 `config.yml`、解析 YAML 子集、核对凭据权限、校验 ingress 与 Access 策略、执行请求矩阵，最后向 `stdout` 输出可迁移摘要并记 `selftest.ok`。任一文件缺失（显式路径）或校验失败都会抛出受控错误，由 `main` 转为 D02 退出码。

```js
// selftest.mjs 第 8/9 段：离线自检主流程与 stdout 摘要
// runSelftest：编排模板渲染、规则校验、策略校验与请求矩阵；成功返回 0，失败抛 CheckError。
// 输入为合并后的 cfg 与命令行 opts；不写磁盘、不联网、不修改 Cloudflare 账号。
async function runSelftest(cfg, opts) {
  // 1) 读取 config.yml 模板：命令行 --config-yml > 配置字段 > 默认 ./config.yml
  const ymlPath = opts.configYml || cfg.config_yml;
  emitLog("INFO", "selftest.begin", EXIT_OK, "offline tunnel and access check begin");
  const ymlText = readTextFile(ymlPath, true);
  // 2) 在内存中替换占位符并解析最小 YAML 子集，不把渲染结果写回文件
  const rendered = renderTemplate(ymlText, cfg);
  const doc = parseIngressYaml(rendered);
  // 3) 核对 Linux 凭据文件 0600（离线无凭据时记 WARN），再校验三条 ingress 规则
  const credentialsModeOk = checkCredentialsPermissions(cfg);
  const rules = validateIngress(doc, cfg);
  // 4) 读取并校验 Access 策略声明：命令行 --access-policy > 默认 ./access-policy.json
  const policyPath = opts.accessPolicy || DEFAULT_ACCESS_POLICY;
  const policyText = readTextFile(policyPath, true);
  const access = validateAccessPolicy(policyText, cfg);
  // 5) 执行七个场景的请求矩阵，任一断言失败即抛 E_VERIFY
  const stats = runProbeMatrix(access, rules, cfg);
  // 6) 输出不含 Secret 与凭据内容的摘要，供人工与规则名回填核对
  process.stdout.write([
    `tunnel check: tunnel_id=${cfg.tunnel_id} allowed_host=${cfg.allowed_host} ` +
    `decoy_host=${cfg.decoy_host} prefix=${cfg.uri_prefix}`,
    `ports: local=${cfg.local_port} decoy=${cfg.decoy_port} credentials_mode_ok=${credentialsModeOk ? 1 : 0}`,
    `ingress: rules=${rules.length} catch_all=http_status:404`,
    `access: domain=${access.domain} path=${access.path} service_auth_only=1 bypass=0`,
    `probes: allowed=${stats.allowed} denied_access=${stats.denied_access} ` +
    `denied_ingress=${stats.denied_ingress} decoy=${stats.decoy}`,
    "self-check ok",
    "",
  ].join("\n"));
  emitLog("INFO", "selftest.ok", EXIT_OK,
    "offline tunnel and access check passed (no Cloudflare connection)");
  return EXIT_OK;
}
```
条件：见卡头前提；`config.yml` 与 `access-policy.json` 须存在于当前目录或用 `--config-yml`/`--access-policy` 指向；显式文件缺失退出 1，模板或策略不符退出 3。
检测/噪声：只产生本机文件读取、`stdout` 摘要与 `stderr` JSON Lines；摘要只含非敏感字段，`credentials_mode_ok` 为权限检查布尔标记，不输出凭据文件内容或 Secret。

### 12. 入口与退出码收束

本段是 `selftest.mjs` 的第 9/9 段：`main` 统一处理 `--help`、配置加载与 `runSelftest`，把 `CheckError` 原样映射为 D02 退出码与 `E_*` 短码，未预期异常归 `E_INTERNAL`（退出 2）；末尾通过 `process.exitCode` 赋值让 `stdout`/`stderr` 完整刷新。

```js
// selftest.mjs 第 9/9 段：入口与退出码收束
// main：解析参数、加载配置并执行离线自检；输入 argv，返回 D02 退出码 0–4。
// 失败分支：CheckError 原样透传 code/short/detail；未预期异常只记类型名归 E_INTERNAL(2)。
async function main(argv) {
  try {
    // 先解析参数；--help 不读配置直接返回 0
    const opts = parseArgs(argv);
    if (opts.help) { usage(); return EXIT_OK; }
    // 完成四层配置合并与字段校验，设置日志阈值
    const cfg = loadRuntimeConfig(opts);
    // 执行离线自检并透传成功退出码
    return await runSelftest(cfg, opts);
  } catch (err) {
    // 受控错误原样透传 code/short/detail；未预期异常只记类型名，不泄漏配置或 Secret
    const controlled = err instanceof CheckError;
    const code = controlled ? err.code : EXIT_INTERNAL;
    const short = controlled ? err.short : "E_INTERNAL";
    const detail = controlled ? err.detail : `${err && err.name ? err.name : "Error"}`;
    emitLog("ERROR", "fatal", code, "aborted", { err: `${short}: ${detail}` });
    process.stderr.write(`self-check failed [${short}]: ${detail}\n`);
    return code;
  }
}

// 顶层入口：用 process.exitCode 而非 process.exit，让 stdout/stderr 完整刷新
const exitCode = await main(process.argv.slice(2));
process.exitCode = exitCode;
```
条件：见卡头前提；`--help` 不读配置直接退出 0；`--selftest` 只运行本机离线模型，不联网、不写磁盘；显式文件缺失或字段非法退出 1，JSON/模板/策略/断言失败退出 3，权限被拒退出 4，未预期异常兜底退出 2。
检测/噪声：`--help` 与成功自检只产生本机文件读取、`stdout` 摘要与 `stderr` JSON Lines；`fatal` 日志只含短码与简短原因，不含配置原文、Secret 或 credentials 内容。

## 预期行为与失败分支

`config.yml` 与 Zero Trust Access 侧（以边缘响应、Access 审计与 `cloudflared` 命令输出判断，无进程退出码语义）：

| 情况 | 预期行为 | 观测与日志 |
| --- | --- | --- |
| 合法 Service Token 请求 `https://<ALLOWED_HOST>/<URI_PREFIX>/probe` | Access 通过 Service Auth 校验，边缘按 ingress 首条转发 `http://127.0.0.1:<LOCAL_PORT>` | 边缘 `EdgeResponseStatus=200`、`OriginResponseStatus=200`；Access 审计记 Service Token 使用；connector 日志记到本地端口的代理请求 |
| 匿名请求（缺 `CF-Access-Client-Id`/`CF-Access-Client-Secret`） | Access 返回 403，不触发 ingress 与回源 | 边缘 `EdgeResponseStatus=403`、`OriginResponseStatus` 无值；Access 审计记匿名/鉴权失败 |
| 错误 `<ACCESS_CLIENT_SECRET>` 或已吊销 `<ACCESS_CLIENT_ID>` | Access 返回 403，不回源 | 同上；Access 审计记 Service Token 校验失败 |
| 带合法 Token 但访问 `/admin` 或 `/<URI_PREFIX>x/probe` | 不在 Access 应用路径与 ingress 正则内，落入 `http_status:404` | 边缘 `EdgeResponseStatus=404`、`OriginResponseStatus` 无值；Access 审计无该路径的放行记录 |
| 访问 `https://<DECOY_HOST>/<URI_PREFIX>/probe` | 不在 Access 应用覆盖范围；命中 ingress 次条进入 `http://127.0.0.1:<DECOY_PORT>` | 边缘 200、源站 200（诱饵服务）；connector 日志记诱饵端口；这是预期诱饵吸收，不等于受保护服务泄露 |
| 未登记主机或 `http_status:404` 兜底路径 | 命中末条 catch-all，返回 404，不回源 | 边缘 `EdgeResponseStatus=404`、`OriginResponseStatus` 无值；无本地服务访问 |
| `cloudflared tunnel ingress validate --config <CONFIG_YML>` | 规则语法、顺序与 catch-all 合法时通过 | 退出 0；缺少 catch-all、重复规则或正则非法时非零退出并打印具体行号 |
| `cloudflared tunnel ingress rule --config <CONFIG_YML> https://<ALLOWED_HOST>/<URI_PREFIX>/probe` | 输出命中首条规则及 `http://127.0.0.1:<LOCAL_PORT>` | 退出 0；若命中次条或兜底说明 `hostname`/`path` 顺序或 `<URI_PREFIX>` 写法有误 |
| credentials 文件权限非 0600 或 `TunnelID` 与 `tunnel` 不一致 | connector 拒绝启动或连接失败 | 主机侧 connector 日志记凭据读取/权限错误；`selftest.mjs` 报 `E_VERIFY`（退出 3） |
| Access 策略误留 Bypass 或加入第二个 allow 身份 | 匿名或额外身份可绕过 Service Auth | `selftest.mjs` 报 `E_VERIFY`（退出 3）并阻断；部署前必须修正并复验匿名 403 |

`selftest.mjs` 侧（默认 `lab.test` / `decoy.lab.test` / `api/v1`、注入测试 `tunnel_id`、`access_client_id` 与 `CSKF_ACCESS_CLIENT_SECRET` 时）：

| 情况 | 自检行为 | 退出码与短码 |
| --- | --- | --- |
| `--help` | 只打印用法，不读配置、不读模板 | 0，`E_OK` |
| `--selftest` 七场景矩阵 | 授权 200、匿名 403、错误 Secret 403、旁路 404、兄弟前缀 404、诱饵 200、未知主机 404；摘要 `allowed=1 denied_access=2 denied_ingress=3 decoy=1` | 0，`E_OK`（`selftest.ok`） |
| 显式 `--config`/`CSKF_CONFIG`/`--config-yml`/`--access-policy` 不存在或指向目录 | 不继续合并与求值，输出 `fatal` | 1，`E_ARG` |
| 必填 `tunnel_id`/`access_client_id` 缺失、主机或 `<URI_PREFIX>` 格式非法、端口越界或相同、`CSKF_ACCESS_CLIENT_SECRET` 缺失 | 配置校验失败 | 1，`E_ARG` |
| 配置 JSON 语法错误、BOM、非 UTF-8、空文件、顶层非对象、超 1 MiB；策略 JSON 语法错误 | 文件层拒绝 | 3，`E_JSON` |
| JSON 字段非字符串、模板残留 `<...>`、YAML 子集非法、ingress 顺序或内容不符、Access 含 Bypass、凭据权限非 0600、请求矩阵断言失败 | 输出 `fatal`，不打印 Secret | 3，`E_VERIFY` |
| 配置文件、模板或凭据文件存在但读取权限被拒 | 输出 `fatal` | 4，`E_PERM` |
| 未预期异常 | 输出 `fatal`，只记异常类型名 | 2，`E_INTERNAL` |

按测试配置运行 `node selftest.mjs --selftest` 时，期望 `stdout` 形如（ID、时间戳与 Secret 不打印；写卡时只做静态核对，实际以本地运行为准）：

```text
tunnel check: tunnel_id=00000000000000000000000000000000 allowed_host=lab.test decoy_host=decoy.lab.test prefix=api/v1
ports: local=8443 decoy=8444 credentials_mode_ok=0
ingress: rules=3 catch_all=http_status:404
access: domain=lab.test path=/api/v1 service_auth_only=1 bypass=0
probes: allowed=1 denied_access=2 denied_ingress=3 decoy=1
self-check ok
```

## 对应检测观测

以下观测点来自 R-C2X-104 需求行、Cloudflare 公开日志口径与库内 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；本卡为文档核对，**未在 Cloudflare 账号实测**，字段可用性随套餐与 Logpush 数据集变化，规则名与阈值**写卡时回填**。

- **边缘 HTTP 请求日志（Logpush HTTP requests 数据集，Zone 级）**：重点字段 `ClientRequestHost`、`ClientRequestPath`、`ClientRequestMethod`、`UserAgent`、`EdgeResponseStatus`、`OriginResponseStatus`、`RayID`，辅以 `ClientIP`、`EdgeStartTimestamp`、`EdgeResponseBytes`。判据：受保护主机 `<ALLOWED_HOST>` 下仅 `/<URI_PREFIX>` 前缀的请求可出现 `OriginResponseStatus=200`；匿名请求稳定为 `EdgeResponseStatus=403` 且 `OriginResponseStatus` 为空；旁路路径为 `EdgeResponseStatus=404` 且无源站状态；`<DECOY_HOST>` 的请求在源站侧落到诱饵服务。若受保护路径出现高比例 403 或同一 `ClientIP` 对多路径枚举 UA，属于探测/凭据试错线索。误报：正常业务 Access 过期需重认证、扫描器例行探测、健康检查 404。
- **Access 审计日志（Zero Trust Access Audit Log）**：观测 Service Token 使用（`<ACCESS_CLIENT_ID>`、应用名、策略名、允许/拒绝结果）、403 与匿名访问、Service Token 的创建/轮换/吊销事件。异常形态包括同一 Client ID 在短时间内出现在多个 `ClientIP`、`UserAgent` 或 ASN（凭据泄露或共享）、匿名访问 `<ALLOWED_HOST>/<URI_PREFIX>` 突增、策略中突然出现 Bypass 或额外 allow 身份。把 Access 审计与边缘日志按 `RayID`/时间戳关联，可区分「Access 403（未到源站）」与「源站 403/404」。规则名与阈值**写卡时回填**。
- **connector 日志与本地回环服务**：`cloudflared` 进程日志（启动、隧道注册、ingress 命中、`origin` 连接错误、重连）与本地 `<LOCAL_PORT>`/`<DECOY_PORT>` 服务访问日志应能按路径与时间对齐；正常路径下 connector 日志只出现回环端口的代理连接，不应出现来自外部地址的直连。用 `ss -lntp` 或 `Get-NetTCPConnection -State Listen` 核对两个服务只监听 `127.0.0.1`，并检查 credentials 文件权限仍为 0600；若出现 `0.0.0.0` 监听，说明前提被破坏。
- **出站长连接与主机侧关联**：connector 主动向 Cloudflare 边缘建立持久出站 QUIC（UDP 7844 优先）或 HTTP2/TCP 443 长连接，无明显入站监听端口；出口代理、防火墙与 Zeek/NetFlow 可见到边缘节点的持续连接、低吞吐周期保活与 QUIC/HTTP2 指纹（ALPN、JA3/JA4 随版本变化）。主机侧可用 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`）、3（`NetworkConnection`：`DestinationIp`、`DestinationPort`）、11（`FileCreate`；仅新建文件时）与 EDR 进程树把 `cloudflared`、0600 credentials 读取、回环监听和出站长连接关联起来，字段与配置见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)。误报：正常运维使用 Cloudflare Tunnel 的办公终端与服务器；应结合自有 `<TUNNEL_ID>`、Access 应用名与 Client ID 白名单降噪，不要仅凭「存在 QUIC 长连接」判定恶意。
- **三份虚构日志样本（仅示意字段，时间戳、ID 与路径均为虚构值）**：

```jsonl
{"ClientRequestHost":"lab.test","ClientRequestPath":"/api/v1/probe","ClientRequestMethod":"GET","UserAgent":"curl/8.24.0","EdgeResponseStatus":200,"OriginResponseStatus":200,"RayID":"0000000000000000"}
{"action":"allow","app":"cskf-lab-tunnel-access","policy":"service-auth-only","auth_type":"service_token","client_id":"00000000-0000-0000-0000-000000000000","result":"allowed"}
{"action":"deny","app":"cskf-lab-tunnel-access","policy":"service-auth-only","result":"403","reason":"anonymous_access"}
{"level":"info","msg":"connection registered","tunnel_id":"00000000000000000000000000000000","protocol":"quic"}
```
条件：以上四行仅展示字段集合与组合判读方式，不是实测输出；`RayID`、隧道 ID 与 Client ID 均为全零或虚构占位，不含真实域名、公网 IP 与 Secret。
检测/噪声：边缘日志的 `OriginResponseStatus` 与 Access 审计的 `auth_type` 组合可区分「Service Token 放行」「匿名 403」「旁路 404」；connector 日志的协议字段只说明传输类型，单独出现不构成恶意判据。

- **ATT&CK 回填**：`T1090.002`（Proxy: External Proxy，<https://attack.mitre.org/techniques/T1090/002/>；cloudflared 作为出站隧道与外部代理隐藏本地回环服务）、`T1573.002`（Encrypted Channel: Asymmetric Cryptography，<https://attack.mitre.org/techniques/T1573.002/>；到 Cloudflare 边缘的 TLS/QUIC 加密长连接），另可关联 `T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071.001/>；HTTP(S) 承载控制请求）。库内 [检测映射](../../C2流量与协议特征/检测映射.md) 的隧道与重定向相关行给出观测层分工；本卡专属 Sigma/Logpush 规则名、查询语句与阈值**写卡时回填**。

## 清理与回滚

- **删除 Access 应用与 Service Token**：在自有 Zero Trust 账号删除 `https://<ALLOWED_HOST>/<URI_PREFIX>` 的 Self-hosted 应用，或先移除唯一 allow 策略并确认测试 Client ID 已吊销；检查策略列表无残留 Bypass。删除本地注入的 `CSKF_ACCESS_CLIENT_ID`、`CSKF_ACCESS_CLIENT_SECRET` 等会话变量（Bash `unset`，PowerShell `Remove-Item Env:CSKF_*`）；若测试 Secret 曾复用，立即轮换。
- **删除隧道、DNS 路由与凭据**：执行 `cloudflared tunnel delete <TUNNEL_ID>`（删除前先确认没有其他测试业务依赖该隧道），在自有 DNS 区域删除指向该隧道的 CNAME 记录，删除 `/etc/cloudflared/<TUNNEL_ID>.json`（0600 凭据）与 `config.yml` 的本地副本。复验：`cloudflared tunnel info <TUNNEL_ID>` 应提示隧道不存在；从隔离靶场请求 `https://<ALLOWED_HOST>/<URI_PREFIX>/probe` 应连接失败或不再是本测试的 Access/ingress 响应；不对任何非自有域名执行该命令。
- **停止本地测试服务与 connector**：停止按卡搭建的 `<LOCAL_PORT>` 与 `<DECOY_PORT>` 回环服务；若以 systemd 单元运行 connector，执行 `systemctl stop` 与 `systemctl disable` 后删除单元文件并 `systemctl daemon-reload`；用 `ss -lntp` 核对无残留回环监听、用 `ps` 核对无残留 `cloudflared` 进程。
- **清理本地临时文件**：删除临时 `cskf.json`、`access-policy.json` 副本、重定向的 `stderr` 日志、Shell 历史中包含测试 token 的片段与任何渲染后的 `config.yml` 副本；仓库只保留本卡 Markdown，不提交凭据、Secret、日志或编译产物。
- **回滚与复验**：改动前备份 `config.yml` 与策略声明；若误加 Bypass 或放宽 ingress 路径，立即恢复备份并复验匿名请求返回 403、旁路路径返回 404、授权探针返回 200；若凭据疑泄露，先吊销 Access Service Token 并删除隧道，再重建测试环境，不以「仅改权限」代替吊销。恢复测试前修改过的防火墙、出口代理与 DNS 设置，并核对账号审计日志中的隧道/应用变更均已撤销。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-104 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（`隧道/` 计划路径；本次按限制只写卡文件，未改 README 与交接表）。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）、[server/API契约](../server/API契约.md)（R-C2X-D04）、[重定向器/Worker重定向与诱饵回退](../重定向器/Worker重定向与诱饵回退.md)（R-C2X-100 的边缘过滤与离线自检写法对照）、[重定向器/nginx与iptables规则](../redirector/nginx与iptables规则.md)（自建边缘过滤对照）。
- [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[控制通道与远程任务 README](../../README.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)（主机侧关联观测）。

### 官方文档、标准与外部核对

| 来源 | 地址 | 核对内容 |
| --- | --- | --- |
| Cloudflare Tunnel / cloudflared 配置文档 | <https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/configure-tunnels/> | `tunnel`、`credentials-file`、有序 `ingress` 规则、catch-all 与 `originRequest` 配置口径 |
| Cloudflare `cloudflared tunnel ingress validate` / `ingress rule` | <https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/configure-tunnels/local-management/configuration-file/> | 本地配置校验路由规则与命中查询命令 |
| Cloudflare Zero Trust Access：Self-hosted 应用与 Service Auth | <https://developers.cloudflare.com/cloudflare-one/applications/configure-apps/self-hosted-apps/> ；<https://developers.cloudflare.com/cloudflare-one/identity/service-tokens/> | Self-hosted 应用路径、`CF-Access-Client-Id`/`CF-Access-Client-Secret` 与 Service Auth 策略 |
| Cloudflare Logpush：HTTP requests 数据集 | <https://developers.cloudflare.com/logs/reference/log-fields/zone/http_requests/> | `ClientRequestHost`、`ClientRequestPath`、`UserAgent`、`EdgeResponseStatus`、`OriginResponseStatus`、`RayID` |
| Cloudflare Zero Trust：Access 审计日志 | <https://developers.cloudflare.com/cloudflare-one/insights/logs/audit-logs/> | Service Token 使用、鉴权失败与策略变更审计 |
| Node.js Downloads | <https://nodejs.org/en/download/> | Node.js 20+ 内置模块与 ESM 基线 |
| RFC Editor：RFC 8259 | <https://www.rfc-editor.org/rfc/rfc8259> | JSON 语法；配置不接受注释与尾随逗号 |
| RFC Editor：RFC 9110 | <https://www.rfc-editor.org/rfc/rfc9110> | HTTP 语义与 403/404 状态码含义 |
| MITRE ATT&CK：T1090.002 Proxy: External Proxy | <https://attack.mitre.org/techniques/T1090/002/> | 技术编号与名称，仅作出处标注 |
| MITRE ATT&CK：T1573.002 Encrypted Channel: Asymmetric Cryptography | <https://attack.mitre.org/techniques/T1573.002/> | 技术编号与名称，仅作出处标注 |

以上官方页面只列作入口与核对依据，页面路径、字段名与命令参数可能随 Cloudflare/Node 版本调整；本卡未联网抓取、未安装 cloudflared、未执行 `ingress validate`/`ingress rule`、未在 Cloudflare 账号实测，部署前以目标账号的控制台、`cloudflared --help` 输出与套餐文档为准。

### 许可

本文与所附 `config.yml`、`access-policy.json`、`access-request.sh`、`selftest.mjs` 示例为项目原创内容，采用 MIT 许可（项目补写，编写日期 2026-12-23）。文中引用的 Cloudflare、cloudflared、Zero Trust Access、Node.js、MITRE ATT&CK 名称、字段名与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方组件的使用遵守其原许可。示例中的 `lab.test`、`decoy.lab.test`、`unlisted.lab.test`、`127.0.0.1`、`api/v1`、`8443`、`8444` 与全零 ID 均为隔离靶场占位或虚构值，不包含真实域名、公网 IP、令牌、凭据、密钥与主机信息。
取得日期：2026-12-23。
