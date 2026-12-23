# DNS/ICMP 备用隧道切换脚本（R-C2X-110）
语言/运行时：Bash 5.x 单文件脚本（`dns_icmp_failover.sh`） ｜ 平台与架构：Linux x86_64/aarch64，systemd 245+ ｜ 依赖与版本：`curl` 8.x、`flock`（util-linux 2.37+）、`jq` 1.7+、`systemd`（`systemctl`）、`logger`（util-linux）、`sudo`（非 root 时）、GNU coreutils ｜ 前提与权限：仅授权隔离靶场与自有测试主机；root 或仅获授权对 `<DNS_UNIT>`、`<ICMP_UNIT>` 执行 `systemctl start/stop` 的 sudoers；两个单元分别在 `127.0.0.1:<DNS_LOCAL_PORT>`、`127.0.0.1:<ICMP_LOCAL_PORT>` 暴露本地 SOCKS；测试 DNS 权威域（`.test` 保留域）与自建返回 204 的健康检查端点；出站仅白名单 DNS/ICMP 到自有测试服务器 ｜ 动作：`flock -n <LOCK_FILE>` 防重入 → 按 `<CHECK_INTERVAL>` ±20% 抖动循环 → `probe()` 用 `curl -fsS --max-time 3 --socks5-hostname 127.0.0.1:<PORT> -o /dev/null -w '%{http_code}' <HEALTH_URL>` 判定 204 → 主隧道连续 `<FAIL_THRESHOLD>` 次非 204 后 `systemctl start <ICMP_UNIT>`、确认备用可用再 `systemctl stop <DNS_UNIT>` → 主隧道连续 `<RECOVER_THRESHOLD>` 次恢复且 `<COOLDOWN_SEC>` 冷却结束后切回；双方失败仅保持现状并告警；状态写 `<STATE_FILE>`，状态转换仅经 `logger` ｜ 占位符：`<DNS_UNIT>`、`<ICMP_UNIT>`、`<DNS_LOCAL_PORT>`、`<ICMP_LOCAL_PORT>`、`<HEALTH_URL>`、`<CHECK_INTERVAL>`、`<FAIL_THRESHOLD>`、`<RECOVER_THRESHOLD>`、`<COOLDOWN_SEC>`、`<STATE_FILE>`、`<LOCK_FILE>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-110，面向防守方与学习者，在隔离靶场中说明「DNS 主隧道 + ICMP 备用隧道」双通道切换守护脚本的组成、运行条件、失败分支与检测观测。`dns_icmp_failover.sh` 本身不实现 DNS 或 ICMP 隧道协议，也不启动隧道客户端：`<DNS_UNIT>`（主）与 `<ICMP_UNIT>`（备）由操作者预先部署为 systemd 单元，分别运行 DNS、ICMP 隧道客户端并在 `127.0.0.1:<DNS_LOCAL_PORT>`、`127.0.0.1:<ICMP_LOCAL_PORT>` 暴露本地 SOCKS；脚本只通过 `systemctl start/stop` 成对切换两个单元，用经 SOCKS 的 `curl` 探测 `<HEALTH_URL>` 是否返回 204，并把当前活跃通道、连续失败/恢复计数、上次切换与尝试时间写入 `<STATE_FILE>`。

用途是验证三件事：主通道连续失败后能否「先起备用、确认可用、再停主单元」；主通道连续恢复且冷却期结束后能否对等切回；双方都失败时能否保持现状、只告警而不反复重启。所有示例只使用 `127.0.0.1` 回环端口、`.test` 测试域名、自建返回 204 的测试端点和占位符，不写真实域名、公网 IP、令牌、密钥或外部服务地址；脚本只做单机状态机与受限 `systemctl` 调用，不执行隧道载荷、不读取凭据、不修改 DNS 区域或防火墙规则。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。同目录其他隧道封装见 [frp 隧道与系统服务封装](frp隧道与系统服务封装.md)（R-C2X-103）、[Chisel 封装与认证配置](Chisel封装与认证配置.md)（R-C2X-105）、[Cloudflare Tunnel 与访问策略](CloudflareTunnel与访问策略.md)（R-C2X-104）；DNS 隧道编码与机制见 [DNS与DoH隧道](../channel/DNS与DoH隧道.md)、[DNS权威服务端编解码](../transport/DNS权威服务端编解码.md)。

证据状态：**文档核对**。脚本与配置按交接需求行、Bash 语法、D02 约定与各工具公开手册逐行静态核对，**未在 Linux systemd 主机上实际启动两个隧道单元、未执行真实 `systemctl start/stop`、未采集 DNS/ICMP 抓包或 syslog/journald 日志**，因此不写成 `靶场实测`；`bash -n` 只作为语法校验，不替代实测。

### 调用链关键约定与易错点

1. **两个单元的职责与切换顺序**。`<DNS_UNIT>`（主）与 `<ICMP_UNIT>`（备）是独立的 systemd 服务，各自把本地 SOCKS 只绑在 `127.0.0.1:<DNS_LOCAL_PORT>`、`127.0.0.1:<ICMP_LOCAL_PORT>`。切换方向固定为「`systemctl start` 目标单元 → 用目标端口的 `probe()` 确认返回 204 → `systemctl stop` 原单元」；**不得先停原单元再起目标单元**，否则健康检查失败会放大为双断。脚本不调用 `systemctl restart`，也不对双方失败自动起停，避免来回重启。
2. **单实例与状态文件**。脚本用 `flock -n <LOCK_FILE>` 的非阻塞形式（打开 `<LOCK_FILE>` 后持有 fd 9 再 `flock -n 9`）阻止同一状态文件被两个守护实例并发切换；锁被占用时记一条 `lock.busy` WARN 并退出 0，保持幂等。`<STATE_FILE>` 用同目录临时文件加 `mv` 原子替换、权限 0600，字段为 `ACTIVE`、`FAIL_COUNT`、`RECOVER_COUNT`、`LAST_SWITCH`、`LAST_ATTEMPT`、`DEGRADED`、`UPDATED_EPOCH`；不用 `source` 读取，避免被改写后执行命令。
3. **探测口径与返回码**。`probe()` 严格使用 `curl -fsS --max-time 3 --socks5-hostname 127.0.0.1:<PORT> -o /dev/null -w '%{http_code}' <HEALTH_URL>`：`--socks5-hostname` 把健康检查主机名交给 SOCKS 代理侧解析，避免本机 DNS 绕过隧道；`--max-time 3` 限制单次等待；`-f` 让 4xx/5xx 以非 0 退出，`-w` 输出 HTTP 状态码。只有 **204** 视为可用；000（连接/代理/超时失败）、其他 3xx/4xx/5xx 与空值均判非 204。`probe()` 在 `probe.result` 日志中区分 `E_TIMEOUT`（curl 28）、`E_NET`（000）与 `E_VERIFY`（其他非 204 状态码），不把健康失败写成进程退出码（`--once` 除外）。
4. **连续阈值与冷却**。主隧道活跃时，连续失败计数 `FAIL_COUNT` 达到 `<FAIL_THRESHOLD>` 才允许切备用；任何一次成功都清零。备用活跃时，主隧道连续成功计数 `RECOVER_COUNT` 达到 `<RECOVER_THRESHOLD>` 才允许切回；任一次失败清零。任何切换尝试（含失败尝试）更新 `LAST_ATTEMPT`，距它不足 `<COOLDOWN_SEC>` 时抑制重试；切回还要求距 `LAST_SWITCH` 不少于 `<COOLDOWN_SEC>`，满足「切换间隔 + 恢复冷却」双重约束。
5. **确认与停止失败的处理**。备用启动后由 `confirm_probe()` 最多探测 3 次、每次间隔 1 秒；若仍非 204，则**不停主单元、不把 `ACTIVE` 改成 icmp**，记录 `switch.verify_failed`、标记 `DEGRADED=1` 并经 `logger` 输出 `state.degraded`，已尝试启动的备单元保持原状，等冷却期后再评估（不做 start/stop 抖动）。若确认成功但 `systemctl stop <DNS_UNIT>` 失败，同样保持 `ACTIVE=dns` 并告警；切回路径对主单元启动/确认/备单元停止失败采用对称处理。
6. **双方失败只保持现状**。`ACTIVE=icmp` 时同时探测主、备两个本地 SOCKS；两者都非 204 时脚本**不执行任何 `systemctl start/stop`**，只保存计数、置 `DEGRADED=1` 并输出一次 `state.degraded` 告警；后续周期仍双方失败时不重复刷状态转换日志。任一侧恢复（当前备用健康或主隧道连续恢复达标）再清除 `DEGRADED` 并记录 `state.recovered`。
7. **循环抖动与模式**。每次循环休眠取 `<CHECK_INTERVAL>` 的 ±20%（最小 1 秒）随机偏移，避免固定探测周期在流量与日志上形成完全等间隔指纹；`--once` 只跑一轮并按 `CYCLE_RC` 返回（0 健康或切换完成，2 不健康/确认或动作失败，4 权限失败），适合逐段教学；`--dry-run` 仅允许配合 `--once`，真实执行探测与日志，但不调用 `systemctl`、不写状态文件，因此确认探测反映的是实际未启动的备用端口，不能当作切换成功。`--selftest` 只校验配置、依赖与状态文件，强制日志到 stderr，不探测、不加锁、不写任何文件。
8. **日志职责分离**。状态转换（`state.switch`、`state.degraded`、`state.recovered`）**只经 `logger -t cskf-tunnel-switch -p daemon.notice`** 写入 syslog，消息为 `component=tunnel-switch event=... key=value...`；其余事件（`config.loaded`、`probe.result`、`systemctl.*`、`switch.*`、`cycle.*`、`fatal`、`selftest.ok`、`daemon.stop`）按 D02 第 4 节写 JSON Lines 到 `<LOG_FILE>`（`-` 则 stderr），便于与 syslog 状态机分开采集。日志不写响应体、查询串、凭据与真实主机信息。
9. **权限最小化与注入边界**。root 运行直接调用 `systemctl`；非 root 用 `sudo -n systemctl start|stop <UNIT>`，sudoers 只应允许该用户对这两个单元执行这四条命令（不加 `restart`、`enable`、通配符或 `sh -c`）。单元名只允许 `[A-Za-z0-9][A-Za-z0-9_.@-]*\.service` 且两者不同，动作只允许 `start`/`stop`、单元只允许配置中的两个，参数不经过 shell 拼接，防止命令行注入到其他服务。
10. **测试前提与边界**。测试 DNS 权威域使用 `.test` 保留域（例如 `lab.test`），健康端点由自建测试服务返回 204；防火墙只放行到自有测试服务器的 DNS/ICMP 白名单，不开放公网转发。隧道客户端自身的行为、加密与认证不在本卡范围内，由两个 systemd 单元及其他卡负责；本卡不得用于对未授权主机部署或规避第三方服务条款。

## 配置、占位符与日志

占位符按 D02 第 2 节与 R-C2X-110 需求行，只列本卡用到的项：`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` 为 D02 既有占位符；其余十一项按需求行在本卡声明（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。JSON 字段名使用小写加下划线，环境变量为 `CSKF_` 加大写字段名；四层优先级为命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 脚本默认值。

| 占位符 | 类型与默认值 | JSON 字段 / 环境变量 / 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- |
| `<DNS_UNIT>`（本卡声明） | string，默认 `cskf-dns-tunnel.service` | `dns_unit` / `CSKF_DNS_UNIT` / `--dns-unit` | 主 DNS 隧道 systemd 单元；须为 `.service`、安全字符，且与 `<ICMP_UNIT>` 不同 |
| `<ICMP_UNIT>`（本卡声明） | string，默认 `cskf-icmp-tunnel.service` | `icmp_unit` / `CSKF_ICMP_UNIT` / `--icmp-unit` | 备 ICMP 隧道 systemd 单元；同 `<DNS_UNIT>` 约束 |
| `<DNS_LOCAL_PORT>`（本卡声明） | uint16，默认 `1080`；1–65535 | `dns_local_port` / `CSKF_DNS_LOCAL_PORT` / `--dns-local-port` | 主隧道本地 SOCKS 端口，探测 `127.0.0.1:<DNS_LOCAL_PORT>` |
| `<ICMP_LOCAL_PORT>`（本卡声明） | uint16，默认 `1081`；1–65535，与主端口不同 | `icmp_local_port` / `CSKF_ICMP_LOCAL_PORT` / `--icmp-local-port` | 备隧道本地 SOCKS 端口，确认备用可用时探测 |
| `<HEALTH_URL>`（本卡声明） | url，默认 `http://127.0.0.1:18080/healthz`；仅 `http/https://host[:port]/path`，≤512，无查询串/片段 | `health_url` / `CSKF_HEALTH_URL` / `--health-url` | 经 SOCKS 探测的健康端点，期望返回 204；默认指向自建回环测试服务 |
| `<CHECK_INTERVAL>`（本卡声明） | uint32，默认 `30` 秒；1–86400 | `check_interval` / `CSKF_CHECK_INTERVAL` / `--check-interval` | 循环基准间隔，实际休眠 ±20% 抖动且至少 1 秒 |
| `<FAIL_THRESHOLD>`（本卡声明） | uint32，默认 `3`；1–100 | `fail_threshold` / `CSKF_FAIL_THRESHOLD` / `--fail-threshold` | 主隧道连续非 204 次数阈值，达到后才尝试切备用 |
| `<RECOVER_THRESHOLD>`（本卡声明） | uint32，默认 `3`；1–100 | `recover_threshold` / `CSKF_RECOVER_THRESHOLD` / `--recover-threshold` | 主隧道连续 204 次数阈值，达到且冷却后才尝试切回 |
| `<COOLDOWN_SEC>`（本卡声明） | uint32，默认 `300` 秒；0–86400 | `cooldown_sec` / `CSKF_COOLDOWN_SEC` / `--cooldown-sec` | 切换尝试与切回的最小间隔/冷却期 |
| `<STATE_FILE>`（本卡声明） | path，默认 `./tunnel-switch.state`；≤260，父目录须存在 | `state_file` / `CSKF_STATE_FILE` / `--state-file` | 状态机持久化文件，0600 原子写入；与锁文件不同 |
| `<LOCK_FILE>`（本卡声明） | path，默认 `./tunnel-switch.lock`；≤260，父目录须存在 | `lock_file` / `CSKF_LOCK_FILE` / `--lock-file` | `flock -n` 单实例锁文件；与状态文件不同 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内）/ `CSKF_CONFIG` / `--config` | 四层配置文件；≤1 MiB、UTF-8 无 BOM、顶层对象、无尾随内容 |
| `<LOG_FILE>`（D02 2.4） | path 或 `-`，默认 `./cskf.jsonl`；`-` 写 stderr | `log_file` / `CSKF_LOG_FILE` / `--log-file` | JSON Lines 运行日志，0600 追加；`--selftest` 强制写 stderr |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` / `CSKF_LOG_LEVEL` / `--log-level` | 日志过滤阈值；非法值按 `E_ARG` 退出 1 |

隔离靶场 `cskf.json` 示例（只含本卡字段；合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "dns_unit": "cskf-dns-tunnel.service",
  "icmp_unit": "cskf-icmp-tunnel.service",
  "dns_local_port": 1080,
  "icmp_local_port": 1081,
  "health_url": "http://127.0.0.1:18080/healthz",
  "check_interval": 30,
  "fail_threshold": 3,
  "recover_threshold": 3,
  "cooldown_sec": 300,
  "state_file": "./tunnel-switch.state",
  "lock_file": "./tunnel-switch.lock",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`./tunnel-switch.state`、`./tunnel-switch.lock` 与 `./cskf.jsonl` 所在父目录须存在且可写；默认配置不存在时跳过 JSON 层并记 WARN；JSON 块按 RFC 8259 不支持注释与尾随逗号；`log_file` 改为 `-` 时日志写 stderr 便于 systemd/journald 采集。
检测/噪声：读取配置只访问本机文件，不产生隧道流量与 systemd 操作；`config.loaded` 只记单元名、端口、阈值、冷却、日志级别与 `json_loaded` 标记，不打印任何凭据或探针响应内容；未知字段只记字段名。

脚本的 JSON Lines 日志按 D02 第 4 节固定字段输出，组件固定 `tunnel-switch`，固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`；本卡声明扩展字段 `role`（`dns`/`icmp`）、`port`（本地 SOCKS 端口）、`http_code`（三位状态码字符串）、`curl_rc`（curl 退出码）、`from`/`to`（切换方向），不新增其他字段。状态转换不写入 JSONL，只经 `logger -t cskf-tunnel-switch` 输出，格式如 `component=tunnel-switch event=state.switch from=dns to=icmp reason=primary_failed`（另有 `state.degraded`、`state.recovered`）。

一条虚构的切换流程日志示例（时间戳、端口与状态码为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"tunnel-switch","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: dns_unit=cskf-dns-tunnel.service icmp_unit=cskf-icmp-tunnel.service dns_port=1080 icmp_port=1081 check_interval=30 fail_threshold=3 recover_threshold=3 cooldown_sec=300 log_level=INFO json_loaded=true dry_run=0"}
{"ts":"2026-12-23T08:00:00.450Z","level":"WARN","component":"tunnel-switch","event":"probe.result","session_id":"","task_id":"","rc":2,"msg":"probe failed: role=dns port=1080 http_code=000 curl_rc=28","err":"E_TIMEOUT: curl max-time 3 exceeded","role":"dns","port":1080,"http_code":"000","curl_rc":28}
{"ts":"2026-12-23T08:00:30.480Z","level":"WARN","component":"tunnel-switch","event":"probe.result","session_id":"","task_id":"","rc":3,"msg":"probe unhealthy: role=dns port=1080 http_code=503 curl_rc=0","err":"E_VERIFY: http_code 503 (expected 204)","role":"dns","port":1080,"http_code":"503","curl_rc":0}
{"ts":"2026-12-23T08:01:00.510Z","level":"INFO","component":"tunnel-switch","event":"switch.attempt","session_id":"","task_id":"","rc":0,"msg":"primary threshold reached; backup started; confirming backup","from":"dns","to":"icmp"}
{"ts":"2026-12-23T08:01:00.540Z","level":"WARN","component":"tunnel-switch","event":"probe.result","session_id":"","task_id":"","rc":2,"msg":"probe failed: role=icmp port=1081 http_code=000 curl_rc=7","err":"E_NET: socks probe failed","role":"icmp","port":1081,"http_code":"000","curl_rc":7}
{"ts":"2026-12-23T08:01:01.560Z","level":"INFO","component":"tunnel-switch","event":"probe.result","session_id":"","task_id":"","rc":0,"msg":"probe healthy: role=icmp port=1081 http_code=204 curl_rc=0","role":"icmp","port":1081,"http_code":"204","curl_rc":0}
```
条件：仅在已授权隔离靶场运行后查看；`<LOG_FILE>` 权限由脚本设为 0600，重定向/归档副本用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 逐行校验；`--selftest` 时日志只写 stderr。
检测/噪声：日志是切换守护自身的事件记录，不是隧道客户端、systemd 或网络设备的遥测；状态转换只出现在 `logger` 写出的 syslog/journald（标签 `cskf-tunnel-switch`，消息含 `event=state.switch|state.degraded|state.recovered`），不在 JSONL 中重复；`probe.result` 会记录本地端口与状态码，但不会记录健康端点响应体、查询串、凭据或隧道载荷；真实检测需以 systemd 日志、`dns.log`、ICMP 抓包与主机进程审计为准（见收尾「对应检测观测」）。

| 退出码 | 短码 | 触发场景（`dns_icmp_failover.sh` 实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`--once` 中当前活跃隧道健康或切换/切回成功；守护模式收到 TERM/INT 优雅退出；锁被占用（记 `lock.busy` WARN 后退出，保持幂等） |
| 1 | `E_ARG` | 未知参数/缺值；`--dry-run` 未配 `--once`、`--selftest` 与 `--once` 互斥；显式指定的配置不存在；单元名/端口/URL/阈值/路径格式非法或为同一值；状态/锁/日志父目录不存在 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | `--once` 结束时当前活跃隧道不健康或双方失败；`systemctl` 调用失败（root 场景）；确认探测失败；`--selftest` 缺少 `curl`/`flock`/`jq`/`logger`/`systemctl` 等必需命令；`--once` 的 JSONL `probe.result` 中分别以 `rc=2` 标注 `E_NET`/`E_TIMEOUT`、`rc=3` 标注非 204 状态码 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 为空、BOM、超过 1 MiB、语法错误、顶层非对象（`E_JSON`）；JSON 字段类型不符（如端口写成字符串）或非整数（`E_VERIFY`）；`<STATE_FILE>` 行格式/key 值非法（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件存在但不可读；`<LOG_FILE>` 打开或 chmod 失败；`<STATE_FILE>`/临时文件写入或替换失败；`<LOCK_FILE>` 打开/加锁文件不可写；非 root 缺 `sudo`；非 root 模式下 `systemctl start/stop` 权限被拒（`systemctl.failed` 记 `rc=4`，`--once` 返回 4） |

构建：本卡为单文件 Bash 脚本，无编译产物；将 `## 代码单元` 的 9 段按序拼合（去掉段标注注释行）保存为 `dns_icmp_failover.sh` 并 `chmod 700 dns_icmp_failover.sh` 即可（Bash 5.x、GNU coreutils、`jq` 1.7+、`curl` 8.x、`flock` util-linux 2.37+、systemd 245+、`logger`、`sudo`；仅在隔离靶场部署）。

校验：`jq -e . cskf.json >/dev/null && bash -n dns_icmp_failover.sh`（`jq` 1.7+、Bash 5.x，期望均退出 0）；随后运行 `bash dns_icmp_failover.sh --config ./cskf.json --selftest`（只读校验四层合并、状态文件格式与依赖，强制日志到 stderr，不调用 `systemctl`、不发网络探测、不写状态/锁/日志文件，期望 stdout 以 `selftest ok:` 开头且含 `no_actions=1`、退出码 0）；进入靶场联调时先以 `bash dns_icmp_failover.sh --config ./cskf.json --once --dry-run` 观察探测与计划动作，再在已部署两个测试单元与受限 sudoers 的主机上以 `--once` 验证，最后才前台运行守护循环。

## 代码单元

脚本按职责分为 9 段，段首注释标注「`dns_icmp_failover.sh` 第 n/9 段：职责」；将 9 段按序拼合、去掉第 2–9 段首行的段标注注释（保留第 1 段 shebang）即得完整可运行的单文件脚本。下方每个小节依次给出一段解析、该段代码块（块前一句说明用途）与紧邻的 `条件：`、`检测/噪声：` 两行；段边界均落在函数边界，各块 40–150 行。

### 1. 文件头、常量与全局状态

本段定义脚本运行前提、固定常量、隔离靶场默认值、合并后配置与持久化状态变量，以及命令行/JSON 两层原始值和允许字段表。常量与默认值都只面向回环与隔离靶场；真正的配置值在后续段按 D02 四层优先级合并后写入全局变量，供各函数只读使用。

```bash
#!/usr/bin/env bash
# dns_icmp_failover.sh 第 1/9 段：文件头、常量与全局状态
# 用途：R-C2X-110 隔离靶场 DNS/ICMP 备用隧道切换守护脚本，主隧道故障时切备用、恢复且过冷却期后切回。
# 输入：<CONFIG_FILE>/CSKF_CONFIG/--config 指定的 cskf.json、CSKF_* 环境变量与命令行参数；两个 systemd 单元由操作者预先部署。
# 输出：<STATE_FILE> 状态、<LOG_FILE> JSON Lines 运行日志、logger 状态转换；退出码 0–4 按 D02 第 5.1 节。
# 依赖：Bash 5.x、curl 8.x、flock（util-linux 2.37+）、jq 1.7+、systemd 245+、logger、sudo（非 root 时）、GNU coreutils；仅限隔离靶场。
set -u -o pipefail
umask 077

# 固定组件名：所有 JSONL 日志的 component 字段统一取此值，便于与 syslog 状态转换关联。
readonly COMPONENT="tunnel-switch"
# syslog 标签：状态转换仅经 logger 写入，固定标签供日志规则匹配。
readonly SYSLOG_TAG="cskf-tunnel-switch"
# JSON 配置上限 1 MiB（D02 2.4），超限按 E_JSON(3) 拒绝。
readonly MAX_CFG_BYTES=1048576
# 单次循环休眠抖动百分比：±20%，用 Bash $RANDOM 计算，避免固定探测周期。
readonly JITTER_PERCENT=20
# 切换确认：启动单元后最多探测 3 次、每次间隔 1 秒，确认本地 SOCKS 返回 204 再停旧单元。
readonly CONFIRM_ATTEMPTS=3
readonly CONFIRM_DELAY_SEC=1
# 计数器上限：防止状态文件被人工改坏后整数无限增长。
readonly MAX_COUNT=100000

# 默认值：只用于隔离靶场与回环测试，不得作为生产配置；均可被 JSON、环境变量或命令行覆盖。
readonly DEFAULT_CONFIG="./cskf.json"
readonly DEFAULT_DNS_UNIT="cskf-dns-tunnel.service"
readonly DEFAULT_ICMP_UNIT="cskf-icmp-tunnel.service"
readonly DEFAULT_DNS_LOCAL_PORT="1080"
readonly DEFAULT_ICMP_LOCAL_PORT="1081"
readonly DEFAULT_HEALTH_URL="http://127.0.0.1:18080/healthz"
readonly DEFAULT_CHECK_INTERVAL="30"
readonly DEFAULT_FAIL_THRESHOLD="3"
readonly DEFAULT_RECOVER_THRESHOLD="3"
readonly DEFAULT_COOLDOWN_SEC="300"
readonly DEFAULT_STATE_FILE="./tunnel-switch.state"
readonly DEFAULT_LOCK_FILE="./tunnel-switch.lock"
readonly DEFAULT_LOG_FILE="./cskf.jsonl"
readonly DEFAULT_LOG_LEVEL="INFO"

# 运行模式与配置来源：CONFIG_EXPLICIT 区分显式 --config/CSKF_CONFIG 与默认路径。
HELP=0
SELFTEST=0
ONCE=0
DRY_RUN=0
CONFIG_PATH="$DEFAULT_CONFIG"
CONFIG_EXPLICIT=0
JSON_LOADED=0
UNKNOWN_FIELDS=""

# 合并后的最终配置：在 load_config 中写入，后续函数只读；空串表示尚未加载。
DNS_UNIT=""
ICMP_UNIT=""
DNS_LOCAL_PORT=""
ICMP_LOCAL_PORT=""
HEALTH_URL=""
CHECK_INTERVAL=""
FAIL_THRESHOLD=""
RECOVER_THRESHOLD=""
COOLDOWN_SEC=""
STATE_FILE=""
LOCK_FILE=""
LOG_FILE=""
LOG_LEVEL=""
LOG_RANK=1
LOG_READY=0

# 持久化状态：与 <STATE_FILE> 字段对应；ACTIVE 取 dns 或 icmp，DEGRADED=1 表示双方都不可用但仍保持原状态。
ACTIVE="dns"
FAIL_COUNT=0
RECOVER_COUNT=0
LAST_SWITCH=0
LAST_ATTEMPT=0
DEGRADED=0
STATE_TMP=""

# 单轮与信号状态：PROBE_CODE 保存最近一次 curl 的 HTTP 状态码；CYCLE_RC 供 --once 作为退出码。
PROBE_CODE="000"
STOP_REQUESTED=0
CYCLE_RC=0
SWITCH_RC=0
SLEEP_PID=""
SYSTEMCTL_RC=0
SYSTEMCTL_ERR=""

# 命令行与 JSON 层原始值：只记录实际出现的键，以区分未设置与显式空串。
declare -A CLI_VAL=()
declare -A JSON_VAL=()
# 配置中允许出现的字段名，未知字段只告警不处理。
readonly KNOWN_FIELDS="dns_unit icmp_unit dns_local_port icmp_local_port health_url check_interval fail_threshold recover_threshold cooldown_sec state_file lock_file log_file log_level"
```
条件：见卡头前提；Bash 5.x、GNU coreutils、`date`/`logger` 等基础命令可用；所有默认值只指向回环地址与隔离靶场，不包含真实地址、域名、令牌或密钥。
检测/噪声：无独立行为，本段只声明常量与变量，不读文件、不发网络请求、不调用 systemd；随主流程（配置加载与守护循环）触发。

### 2. JSON Lines 日志、fatal 退出与 logger 状态转换辅助

本段提供 `json_escape`、`utc_now`、`level_rank`、`emit_log`、`die` 与 `log_transition`。`emit_log` 按 D02 固定字段写 JSON Lines 到 `<LOG_FILE>`（未初始化、`-` 或 selftest 时写 stderr），`log_transition` 只通过 `logger` 写状态转换，两条通道互不替代；`die` 统一输出 `fatal` 后按退出码 0–4 结束进程。

```bash
# dns_icmp_failover.sh 第 2/9 段：JSON Lines 日志、fatal 退出与 logger 状态转换辅助
# json_escape：按 RFC 8259 转义日志 msg/err 中的反斜杠、双引号与控制字符；输入字符串，输出转义文本，无失败分支。
json_escape() {
  local s="$1"
  # 先转义反斜杠再转义双引号，避免把新插入的反斜杠重复处理。
  s="${s//\\/\\\\}"
  s="${s//\"/\\\"}"
  # 换行、回车与制表符转成短转义，保证一条日志只占一行。
  s="${s//$'\n'/\\n}"
  s="${s//$'\r'/\\r}"
  s="${s//$'\t'/\\t}"
  printf '%s' "$s"
}
# utc_now：输出 RFC 3339 UTC 毫秒时间戳（末尾带 Z）；输入为系统时钟，无失败分支。
utc_now() {
  # GNU date 的 %3N 提供毫秒精度，统一 UTC 便于跨主机对齐。
  date -u '+%Y-%m-%dT%H:%M:%S.%3NZ'
}
# level_rank：把级别名映射为 0..3；未知级别返回 -1，供参数校验与过滤使用。
level_rank() {
  case "$1" in
    DEBUG) printf '0' ;;
    INFO) printf '1' ;;
    WARN) printf '2' ;;
    ERROR) printf '3' ;;
    *) printf '%s' '-1' ;;
  esac
}
# emit_log：按 D02 第 4 节写一行 JSON Lines 到 <LOG_FILE> 或 stderr；写失败不改变业务退出码。
# 参数：level event rc msg [err] [remote_addr] [bytes] [extra]；extra 是调用方构造的已转义 JSON 成员串。
emit_log() {
  local level="$1" event="$2" rc="$3" msg="$4" err="${5:-}" remote="${6:-}" bytes="${7:--1}" extra="${8:-}"
  local rank line
  rank="$(level_rank "$level")"
  # 非法级别或低于 <LOG_LEVEL> 时直接返回，不写日志。
  if [[ "$rank" -lt 0 || "$rank" -lt "$LOG_RANK" ]]; then return 0; fi
  # 固定字段按 D02 4.1 拼接；本卡无会话与任务上下文，session_id/task_id 恒为空串。
  line="{\"ts\":\"$(utc_now)\",\"level\":\"${level}\",\"component\":\"${COMPONENT}\",\"event\":\"${event}\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":${rc},\"msg\":\"$(json_escape "${msg:0:256}")\""
  # 可选字段只在非空时追加，不写 null。
  if [[ -n "$err" ]]; then line+=",\"err\":\"$(json_escape "${err:0:256}")\""; fi
  if [[ -n "$remote" ]]; then line+=",\"remote_addr\":\"$(json_escape "$remote")\""; fi
  if [[ "$bytes" =~ ^[0-9]+$ ]]; then line+=",\"bytes\":${bytes}"; fi
  # extra 只由本卡以固定模板构造（枚举与整数），避免注入非法 JSON。
  if [[ -n "$extra" ]]; then line+=",${extra}"; fi
  # selftest 或日志未初始化时写 stderr，其余追加到受控日志文件；写失败不覆盖主流程结果。
  if [[ "$LOG_READY" -eq 0 || "$LOG_FILE" == "-" || -z "$LOG_FILE" ]]; then
    printf '%s}\n' "$line" >&2
  else
    printf '%s}\n' "$line" >> "$LOG_FILE" 2>/dev/null || true
  fi
}
# die：写 fatal 日志并按 D02 退出码 0–4 退出；不返回。
die() {
  local code="$1" short="$2" detail="$3"
  # 先记录短码与原因再退出，确保与对应退出码一致。
  emit_log "ERROR" "fatal" "$code" "aborted" "${short}: ${detail}"
  exit "$code"
}
# log_transition：状态转换只经 logger 写入 syslog；输入 event 与固定 key=value 串，无返回值。
log_transition() {
  local event="$1" detail="$2"
  # 消息只含固定标识与状态/单元名，不写响应体与凭据。
  if ! logger -t "$SYSLOG_TAG" -p daemon.notice -- "component=${COMPONENT} event=${event} ${detail}" 2>/dev/null; then
    # logger 失败时只记录运行错误，不改写状态文件；真实状态以 <STATE_FILE> 为准。
    emit_log "WARN" "logger.failed" 2 "logger write failed for state transition" "E_INTERNAL: logger unavailable"
  fi
}
```
条件：见卡头前提；`logger` 标准工具可用且 syslog/journald 可写；`<LOG_FILE>` 为 `-`、`--selftest` 或日志未初始化时 JSONL 写 stderr；写日志失败不影响业务状态，但 `die` 仍按传入退出码结束。
检测/噪声：`log_transition` 在 syslog 中产生标签 `cskf-tunnel-switch`、消息含 `component=tunnel-switch event=state.*` 的记录；`emit_log` 产生 `component=tunnel-switch` 的 JSON Lines。两者字段固定、不含响应体、查询串与凭据，属于切换守护自身的本地记录，不等于网络侧遥测。

### 3. 命令行解析与 JSON 配置读取

本段包含 `usage`、`parse_args`、`read_json_config`：前者打印用法，第二段把选项收集到 `CLI_VAL` 并拒绝未知参数、缺值与互斥模式，第三段按 `--config` > `CSKF_CONFIG` > 默认路径定位 `<CONFIG_FILE>`，检查大小、BOM 与顶层对象后用 `jq` 读取本卡 13 个已知字段，区分缺失、类型错误与非负整数错误。

```bash
# dns_icmp_failover.sh 第 3/9 段：命令行解析与 JSON 配置读取
# usage：输出用法说明；无输入，无返回值，不访问文件、网络或 systemd。
usage() {
  cat <<'EOF'
用法：dns_icmp_failover.sh [选项]
  --config <文件>             JSON 配置路径（默认 ./cskf.json；也读 CSKF_CONFIG）
  --dns-unit <名称>           主 DNS 隧道 systemd 单元（默认 cskf-dns-tunnel.service）
  --icmp-unit <名称>          备 ICMP 隧道 systemd 单元（默认 cskf-icmp-tunnel.service）
  --dns-local-port <端口>     主隧道本地 SOCKS 端口（默认 1080）
  --icmp-local-port <端口>    备隧道本地 SOCKS 端口（默认 1081）
  --health-url <URL>          健康检查端点，期望返回 204（默认 http://127.0.0.1:18080/healthz）
  --check-interval <秒>       循环基准间隔（默认 30，范围 1–86400，±20% 抖动）
  --fail-threshold <次数>     主隧道连续失败阈值（默认 3）
  --recover-threshold <次数>  主隧道连续恢复阈值（默认 3）
  --cooldown-sec <秒>         切换冷却与最小切换间隔（默认 300）
  --state-file <文件>         状态文件路径（默认 ./tunnel-switch.state）
  --lock-file <文件>          重入锁文件路径（默认 ./tunnel-switch.lock）
  --log-file <文件|->         JSONL 日志路径，- 写 stderr（默认 ./cskf.jsonl）
  --log-level <级别>          DEBUG/INFO/WARN/ERROR（默认 INFO）
  --once                      只执行一轮后按结果退出（0 健康/切换成功，2 不健康或动作失败）
  --dry-run                   仅配合 --once：探测与日志真实，但不调用 systemctl、不写状态
  --selftest                  只校验配置、依赖与状态文件，不发探测、不改 systemd、不写状态
  --help                      显示本帮助并退出 0
EOF
}
# parse_args：解析命令行参数到 CLI_VAL/CLI_CONFIG；未知参数或缺值按 E_ARG(1) 退出。
parse_args() {
  local arg key val
  # 逐项扫描参数；需要值的选项统一从下一个位置读取，缺失或空值直接报参数错误。
  while [[ $# -gt 0 ]]; do
    arg="$1"
    case "$arg" in
      --help|-h) HELP=1; shift; continue ;;
      --selftest) SELFTEST=1; shift; continue ;;
      --once) ONCE=1; shift; continue ;;
      --dry-run) DRY_RUN=1; shift; continue ;;
      --config) CONFIG_EXPLICIT=1; key="config" ;;
      --dns-unit) key="dns_unit" ;;
      --icmp-unit) key="icmp_unit" ;;
      --dns-local-port) key="dns_local_port" ;;
      --icmp-local-port) key="icmp_local_port" ;;
      --health-url) key="health_url" ;;
      --check-interval) key="check_interval" ;;
      --fail-threshold) key="fail_threshold" ;;
      --recover-threshold) key="recover_threshold" ;;
      --cooldown-sec) key="cooldown_sec" ;;
      --state-file) key="state_file" ;;
      --lock-file) key="lock_file" ;;
      --log-file) key="log_file" ;;
      --log-level) key="log_level" ;;
      # 未知选项或位置参数视为参数错误，避免静默忽略造成错误配置。
      *) die 1 "E_ARG" "unknown option: ${arg}" ;;
    esac
    # 所有配置选项都必须紧跟一个非空值；值以下一个参数原样保存，不做 shell 求值。
    if [[ $# -lt 2 || -z "$2" ]]; then die 1 "E_ARG" "missing value for ${arg}"; fi
    val="$2"
    CLI_VAL["$key"]="$val"
    shift 2
  done
  # --dry-run 不允许长期守护运行，防止“看起来切换了但未写状态”的误用。
  if [[ "$DRY_RUN" -eq 1 && "$ONCE" -eq 0 ]]; then
    die 1 "E_ARG" "--dry-run must be used together with --once"
  fi
  # --once 与 --selftest 同时出现时直接拒绝，避免自检意外触发切换。
  if [[ "$SELFTEST" -eq 1 && "$ONCE" -eq 1 ]]; then
    die 1 "E_ARG" "--selftest and --once are mutually exclusive"
  fi
  return 0
}
# read_json_config：解析 <CONFIG_FILE> 路径并用 jq 读取本卡已知字段；错误映射到 E_ARG/E_PERM/E_JSON/E_VERIFY。
read_json_config() {
  local cfg size bom typ key val
  # 配置路径优先级：命令行 --config > CSKF_CONFIG > 默认 ./cskf.json；空环境变量视为未设置。
  if [[ -v "CLI_VAL[config]" ]]; then cfg="${CLI_VAL[config]}"
  elif [[ -n "${CSKF_CONFIG-}" ]]; then cfg="${CSKF_CONFIG}"; CONFIG_EXPLICIT=1
  else cfg="$DEFAULT_CONFIG"; fi
  CONFIG_PATH="$cfg"
  # 显式指定但不存在按 E_ARG(1)；默认路径不存在则跳过文件层继续走环境变量与默认值。
  if [[ ! -e "$CONFIG_PATH" ]]; then
    if [[ "$CONFIG_EXPLICIT" -eq 1 || -v "CLI_VAL[config]" ]]; then
      die 1 "E_ARG" "config file not found: ${CONFIG_PATH}"
    fi
    return 0
  fi
  # 存在但不是普通文件按 E_ARG；不可读按 E_PERM。
  if [[ ! -f "$CONFIG_PATH" ]]; then die 1 "E_ARG" "config path is not a regular file"; fi
  if [[ ! -r "$CONFIG_PATH" ]]; then die 4 "E_PERM" "config file is not readable"; fi
  # 超过 1 MiB 按 E_JSON 拒绝，避免把大文件交给 jq 占用内存。
  size="$(wc -c < "$CONFIG_PATH" 2>/dev/null || printf '0')"
  if [[ ! "$size" =~ ^[0-9]+$ || "$size" -gt "$MAX_CFG_BYTES" ]]; then
    die 3 "E_JSON" "config file exceeds 1 MiB or size unavailable"
  fi
  # UTF-8 BOM 按 D02 拒绝，防止 jq 或后续解析游标偏移；空文件由 jq 判为语法错误。
  bom="$(head -c 3 -- "$CONFIG_PATH" 2>/dev/null | od -An -tx1 | tr -d ' \n')"
  if [[ "$bom" == "efbbbf" ]]; then die 3 "E_JSON" "config file must not start with UTF-8 BOM"; fi
  # 先验证 JSON 语法与顶层必须是对象；jq 不可用已在 check_requirements 中拦截。
  if ! jq -e 'type == "object"' "$CONFIG_PATH" >/dev/null 2>&1; then
    die 3 "E_JSON" "config file is not a valid top-level JSON object"
  fi
  # 逐字段读取：缺失跳过；整数只接受非负十进制；类型不符按 E_VERIFY(3)。
  for key in dns_unit icmp_unit dns_local_port icmp_local_port health_url check_interval fail_threshold recover_threshold cooldown_sec state_file lock_file log_file log_level; do
    typ="$(jq -r --arg k "$key" 'if has($k) then .[$k] | type else "missing" end' "$CONFIG_PATH" 2>/dev/null)" || \
      die 3 "E_JSON" "jq failed while reading field ${key}"
    [[ "$typ" == "missing" ]] && continue
    case "$key" in
      dns_local_port|icmp_local_port|check_interval|fail_threshold|recover_threshold|cooldown_sec)
        # 数值字段必须是 JSON number 且为整数，禁止字符串、布尔、负值与小数。
        [[ "$typ" == "number" ]] || die 3 "E_VERIFY" "field ${key} must be a number"
        val="$(jq -r --arg k "$key" '.[$k]' "$CONFIG_PATH" 2>/dev/null)" || die 3 "E_JSON" "jq failed while reading field ${key}"
        [[ "$val" =~ ^[0-9]+$ ]] || die 3 "E_VERIFY" "field ${key} must be a non-negative integer"
        ;;
      *)
        # 其余字段必须是 JSON string；空串在后续校验中按必填/格式规则处理。
        [[ "$typ" == "string" ]] || die 3 "E_VERIFY" "field ${key} must be a string"
        val="$(jq -r --arg k "$key" '.[$k]' "$CONFIG_PATH" 2>/dev/null)" || die 3 "E_JSON" "jq failed while reading field ${key}"
        ;;
    esac
    # 保存 JSON 层原始值；后续合并按 CLI > 环境变量 > JSON > 默认值取值。
    JSON_VAL["$key"]="$val"
  done
  # 未知字段只记录名字，待日志初始化后以 WARN 提示一次，不打印字段值。
  while IFS= read -r key; do
    [[ -z "$key" ]] && continue
    case " ${KNOWN_FIELDS} " in
      *" ${key} "*) ;;
      *) UNKNOWN_FIELDS+="${key} " ;;
    esac
  done < <(jq -r 'keys[]' "$CONFIG_PATH" 2>/dev/null || true)
  JSON_LOADED=1
  return 0
}
```
条件：见卡头前提；`jq` 1.7+ 可用；默认 `<CONFIG_FILE>` 不存在时跳过 JSON 层，显式 `--config`/`CSKF_CONFIG` 不存在退出 1；不可读退出 4；BOM、超过 1 MiB、非对象或语法错误退出 3（`E_JSON`），字段类型或整数格式错误退出 3（`E_VERIFY`）。
检测/噪声：只读取本机配置路径并调用 `jq` 子进程，不发起网络请求、不调用 `systemctl`；`config.unknown` 只记字段名；JSON 中的值仅在合并校验后用于生成日志摘要，不含凭据与敏感字段。

### 4. 四层配置合并、格式校验与日志初始化

本段实现 `pick_str`、`is_uint_range`、`valid_path_text`、`check_parent_dir`、`validate_config`、`init_log` 与 `load_config`。合并严格按 D02 优先级完成，随后校验单元名、端口、健康 URL、阈值范围、路径父目录与日志级别；日志文件初始化为 0600，`--selftest` 强制写 stderr，最终输出 `config.loaded` 摘要与未知字段告警。

```bash
# dns_icmp_failover.sh 第 4/9 段：四层配置合并、格式校验与日志初始化
# pick_str：按 D02 优先级（CLI > CSKF_* 环境变量 > JSON 字段 > 默认值）取字符串；空环境变量视为未设置。
pick_str() {
  local key="$1" env_name="$2" default_val="$3"
  local env_val="${!env_name-}"
  # CLI 显式提供（包括空串）优先；空串留给后续格式校验拒绝。
  if [[ -v "CLI_VAL[$key]" ]]; then printf '%s' "${CLI_VAL[$key]}"; return 0; fi
  # 非空环境变量覆盖 JSON 与默认值。
  if [[ -n "$env_val" ]]; then printf '%s' "$env_val"; return 0; fi
  # JSON 层只在实际出现该字段时生效。
  if [[ -v "JSON_VAL[$key]" ]]; then printf '%s' "${JSON_VAL[$key]}"; return 0; fi
  printf '%s' "$default_val"
}
# is_uint_range：判断字符串是否为非负十进制整数且落在 [min,max]；返回 0/1。
is_uint_range() {
  local v="$1" min="$2" max="$3" n
  [[ "$v" =~ ^[0-9]+$ ]] || return 1
  # 超过 9 位直接判越界，避免 Bash 算术溢出或八进制误判（10# 前缀仅处理安全长度）。
  [[ ${#v} -le 9 ]] || return 1
  n=$((10#$v))
  (( n >= min && n <= max ))
}
# valid_path_text：路径字段只允许非空、≤260 字符且不含换行与回车。
valid_path_text() {
  local p="$1"
  [[ -n "$p" && ${#p} -le 260 ]] || return 1
  [[ "$p" != *$'\n'* && "$p" != *$'\r'* ]]
}
# check_parent_dir：要求路径的父目录已存在且是目录；不创建目录，缺目录按 E_ARG(1)。
check_parent_dir() {
  local p="$1" parent
  parent="$(dirname -- "$p")"
  [[ -d "$parent" ]] || die 1 "E_ARG" "parent directory does not exist for ${p}"
}
# validate_config：校验合并后的字段格式与相互关系；失败按 D02 退出码终止。
validate_config() {
  local port_re='^[0-9]{1,5}$'
  # 两个单元名必须是 .service 且不能相同；只允许安全字符，避免向 systemctl 传递额外参数或路径。
  if [[ ! "$DNS_UNIT" =~ ^[A-Za-z0-9][A-Za-z0-9_.@-]*\.service$ || "$DNS_UNIT" == *".."* ]]; then
    die 1 "E_ARG" "dns_unit must be a valid .service unit name"
  fi
  if [[ ! "$ICMP_UNIT" =~ ^[A-Za-z0-9][A-Za-z0-9_.@-]*\.service$ || "$ICMP_UNIT" == *".."* ]]; then
    die 1 "E_ARG" "icmp_unit must be a valid .service unit name"
  fi
  if [[ "$DNS_UNIT" == "$ICMP_UNIT" ]]; then die 1 "E_ARG" "dns_unit and icmp_unit must be different"; fi
  # 端口：1–65535 且互不相同，分别对应两个本地 SOCKS 监听。
  if [[ ! "$DNS_LOCAL_PORT" =~ $port_re ]] || ! is_uint_range "$DNS_LOCAL_PORT" 1 65535; then
    die 1 "E_ARG" "dns_local_port must be in 1-65535"
  fi
  if [[ ! "$ICMP_LOCAL_PORT" =~ $port_re ]] || ! is_uint_range "$ICMP_LOCAL_PORT" 1 65535; then
    die 1 "E_ARG" "icmp_local_port must be in 1-65535"
  fi
  if [[ "$DNS_LOCAL_PORT" -eq "$ICMP_LOCAL_PORT" ]]; then die 1 "E_ARG" "local SOCKS ports must differ"; fi
  # 健康检查 URL 只接受 http/https、主机与可选路径，不带查询串/片段，便于日志与规则稳定匹配。
  if [[ ${#HEALTH_URL} -gt 512 || ! "$HEALTH_URL" =~ ^https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~/-]*)?$ ]]; then
    die 1 "E_ARG" "health_url must be http(s)://host[:port]/path without query or fragment"
  fi
  # 阈值与时间参数范围：间隔 1–86400 秒，阈值 1–100，冷却 0–86400 秒。
  is_uint_range "$CHECK_INTERVAL" 1 86400 || die 1 "E_ARG" "check_interval must be in 1-86400"
  is_uint_range "$FAIL_THRESHOLD" 1 100 || die 1 "E_ARG" "fail_threshold must be in 1-100"
  is_uint_range "$RECOVER_THRESHOLD" 1 100 || die 1 "E_ARG" "recover_threshold must be in 1-100"
  is_uint_range "$COOLDOWN_SEC" 0 86400 || die 1 "E_ARG" "cooldown_sec must be in 0-86400"
  # 路径字段：状态、锁、日志必须为合法路径文本且父目录存在；日志允许 "-" 写 stderr。
  valid_path_text "$STATE_FILE" || die 1 "E_ARG" "state_file path invalid"
  valid_path_text "$LOCK_FILE" || die 1 "E_ARG" "lock_file path invalid"
  if [[ "$STATE_FILE" == "$LOCK_FILE" ]]; then die 1 "E_ARG" "state_file and lock_file must differ"; fi
  check_parent_dir "$STATE_FILE"
  check_parent_dir "$LOCK_FILE"
  if [[ "$LOG_FILE" != "-" ]]; then
    valid_path_text "$LOG_FILE" || die 1 "E_ARG" "log_file path invalid"
    check_parent_dir "$LOG_FILE"
  fi
  # 日志级别必须为 D02 四种枚举之一，并计算过滤阈值。
  LOG_RANK="$(level_rank "$LOG_LEVEL")"
  if [[ "$LOG_RANK" -lt 0 ]]; then die 1 "E_ARG" "log_level must be DEBUG/INFO/WARN/ERROR"; fi
}
# init_log：创建/打开日志文件（0600）并输出 config.loaded；selftest 强制写 stderr 以保持只读。
init_log() {
  # selftest 不改写任何文件，日志固定到 stderr。
  if [[ "$SELFTEST" -eq 1 ]]; then
    LOG_FILE="-"; LOG_READY=1
  elif [[ "$LOG_FILE" != "-" ]]; then
    # 父目录已校验；追加打开失败或 chmod 失败按 E_PERM(4) 退出。
    ( umask 077; : >> "$LOG_FILE" ) 2>/dev/null || die 4 "E_PERM" "cannot open log file: ${LOG_FILE}"
    chmod 600 -- "$LOG_FILE" 2>/dev/null || die 4 "E_PERM" "cannot set 0600 on log file: ${LOG_FILE}"
    LOG_READY=1
  else
    LOG_READY=1
  fi
  # 记录合并后的非敏感摘要；不写任何凭据（本卡不含凭据字段）。
  emit_log "INFO" "config.loaded" 0 "config loaded: dns_unit=${DNS_UNIT} icmp_unit=${ICMP_UNIT} dns_port=${DNS_LOCAL_PORT} icmp_port=${ICMP_LOCAL_PORT} check_interval=${CHECK_INTERVAL} fail_threshold=${FAIL_THRESHOLD} recover_threshold=${RECOVER_THRESHOLD} cooldown_sec=${COOLDOWN_SEC} log_level=${LOG_LEVEL} json_loaded=${JSON_LOADED} dry_run=${DRY_RUN}"
  # 未知字段只提示字段名一次，不打印值。
  if [[ -n "$UNKNOWN_FIELDS" ]]; then
    emit_log "WARN" "config.unknown" 0 "unknown config fields ignored: ${UNKNOWN_FIELDS}"
  fi
}
# load_config：读取 JSON 后按四层优先级合并并校验，初始化日志；无返回值，失败按 D02 退出。
load_config() {
  # 先读文件层（可能不存在默认路径），再逐项合并四层来源。
  read_json_config
  DNS_UNIT="$(pick_str dns_unit CSKF_DNS_UNIT "$DEFAULT_DNS_UNIT")"
  ICMP_UNIT="$(pick_str icmp_unit CSKF_ICMP_UNIT "$DEFAULT_ICMP_UNIT")"
  DNS_LOCAL_PORT="$(pick_str dns_local_port CSKF_DNS_LOCAL_PORT "$DEFAULT_DNS_LOCAL_PORT")"
  ICMP_LOCAL_PORT="$(pick_str icmp_local_port CSKF_ICMP_LOCAL_PORT "$DEFAULT_ICMP_LOCAL_PORT")"
  HEALTH_URL="$(pick_str health_url CSKF_HEALTH_URL "$DEFAULT_HEALTH_URL")"
  CHECK_INTERVAL="$(pick_str check_interval CSKF_CHECK_INTERVAL "$DEFAULT_CHECK_INTERVAL")"
  FAIL_THRESHOLD="$(pick_str fail_threshold CSKF_FAIL_THRESHOLD "$DEFAULT_FAIL_THRESHOLD")"
  RECOVER_THRESHOLD="$(pick_str recover_threshold CSKF_RECOVER_THRESHOLD "$DEFAULT_RECOVER_THRESHOLD")"
  COOLDOWN_SEC="$(pick_str cooldown_sec CSKF_COOLDOWN_SEC "$DEFAULT_COOLDOWN_SEC")"
  STATE_FILE="$(pick_str state_file CSKF_STATE_FILE "$DEFAULT_STATE_FILE")"
  LOCK_FILE="$(pick_str lock_file CSKF_LOCK_FILE "$DEFAULT_LOCK_FILE")"
  LOG_FILE="$(pick_str log_file CSKF_LOG_FILE "$DEFAULT_LOG_FILE")"
  LOG_LEVEL="$(pick_str log_level CSKF_LOG_LEVEL "$DEFAULT_LOG_LEVEL")"
  # 合并完成后再统一校验；校验失败按字段类别选择退出码。
  validate_config
  # 日志初始化放在校验之后，确保路径与级别合法后再写文件。
  init_log
}
```
条件：见卡头前提；`<CONFIG_FILE>` 可为空（默认路径缺失时跳过 JSON 层）；显式配置不存在/格式非法退出 1；JSON 错误见上一段；`<LOG_FILE>` 打开或 chmod 失败退出 4；`--selftest` 时日志只写 stderr 且不创建日志文件。
检测/噪声：校验阶段只做本机字符串与目录检查，不访问网络、不调用 `systemctl`；`init_log` 在非 selftest 下创建/追加 `<LOG_FILE>` 并设为 0600，随后产生 `config.loaded` INFO 与可能的 `config.unknown` WARN 日志行；`config.loaded` 不含响应体与凭据。

### 5. 状态文件读写、运行依赖检查与 flock 防重入

本段实现 `cleanup_tmp`、`load_state`、`save_state`、`check_requirements` 与 `acquire_lock`。状态文件用 `key=value` 逐行解析、不执行内容，缺失或空文件按初始主隧道状态；保存时先写同目录 0600 临时文件再用 `mv` 原子替换，`--dry-run` 不落盘；重入锁在 fd 9 上打开 `<LOCK_FILE>` 后执行 `flock -n`，已有实例时记 `lock.busy` 并以 0 退出。

```bash
# dns_icmp_failover.sh 第 5/9 段：状态文件读写、运行依赖检查与 flock 防重入
# cleanup_tmp：删除状态文件原子写入残留的临时文件；输入全局 STATE_TMP，无返回值。
cleanup_tmp() {
  # 只删除带 .tmp. 前缀的自家临时文件，避免误删状态文件或用户文件。
  if [[ -n "${STATE_TMP:-}" && -f "$STATE_TMP" ]]; then rm -f -- "$STATE_TMP" 2>/dev/null || true; fi
}
trap cleanup_tmp EXIT
# load_state：读取 <STATE_FILE> 到全局状态；不存在按初始主隧道状态；格式非法按 E_VERIFY(3) 退出。
load_state() {
  local line key val
  # 状态文件不存在、非普通文件、不可读或为空：按对应分支处理，空文件视为初始状态。
  if [[ ! -e "$STATE_FILE" ]]; then return 0; fi
  if [[ ! -f "$STATE_FILE" ]]; then die 4 "E_PERM" "state file is not a regular file"; fi
  if [[ ! -r "$STATE_FILE" ]]; then die 4 "E_PERM" "state file is not readable"; fi
  if [[ ! -s "$STATE_FILE" ]]; then return 0; fi
  # 逐行解析 key=value；不用 source，防止状态文件被改写后执行任意命令。
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "$line" ]] && continue
    if [[ "$line" != *=* ]]; then die 3 "E_VERIFY" "state file line missing '='"; fi
    key="${line%%=*}"
    val="${line#*=}"
    case "$key" in
      ACTIVE)
        [[ "$val" == "dns" || "$val" == "icmp" ]] || die 3 "E_VERIFY" "state ACTIVE invalid"
        ACTIVE="$val" ;;
      FAIL_COUNT|RECOVER_COUNT)
        if [[ ! "$val" =~ ^[0-9]+$ ]] || ! is_uint_range "$val" 0 "$MAX_COUNT"; then
          die 3 "E_VERIFY" "state ${key} invalid"
        fi
        # 按字段名写回对应计数器，避免 eval。
        if [[ "$key" == "FAIL_COUNT" ]]; then FAIL_COUNT=$((10#$val)); else RECOVER_COUNT=$((10#$val)); fi ;;
      LAST_SWITCH|LAST_ATTEMPT)
        [[ "$val" =~ ^[0-9]+$ && ${#val} -le 12 ]] || die 3 "E_VERIFY" "state ${key} invalid"
        if [[ "$key" == "LAST_SWITCH" ]]; then LAST_SWITCH=$((10#$val)); else LAST_ATTEMPT=$((10#$val)); fi ;;
      DEGRADED)
        [[ "$val" == "0" || "$val" == "1" ]] || die 3 "E_VERIFY" "state DEGRADED invalid"
        DEGRADED="$val" ;;
      UPDATED_EPOCH|*) : ;;
    esac
  done < "$STATE_FILE"
  return 0
}
# save_state：把全局状态以 0600 原子写入 <STATE_FILE>；dry-run 不落盘；写失败按 E_PERM(4) 退出。
save_state() {
  local now
  # dry-run 只模拟决策，不修改状态文件，避免留下未实际切换的假状态。
  if [[ "$DRY_RUN" -eq 1 ]]; then return 0; fi
  now="$(date +%s)"
  STATE_TMP="${STATE_FILE}.tmp.$$"
  # 使用同目录临时文件加 mv 原子替换，防止进程中断留下半写状态。
  if ! ( umask 077; printf 'ACTIVE=%s\nFAIL_COUNT=%s\nRECOVER_COUNT=%s\nLAST_SWITCH=%s\nLAST_ATTEMPT=%s\nDEGRADED=%s\nUPDATED_EPOCH=%s\n' \
      "$ACTIVE" "$FAIL_COUNT" "$RECOVER_COUNT" "$LAST_SWITCH" "$LAST_ATTEMPT" "$DEGRADED" "$now" > "$STATE_TMP" ) 2>/dev/null; then
    rm -f -- "$STATE_TMP" 2>/dev/null || true
    die 4 "E_PERM" "cannot write state temp file in state directory"
  fi
  # 先设 0600 再替换，避免状态文件短暂以宽权限可见。
  if ! chmod 600 -- "$STATE_TMP" 2>/dev/null; then
    rm -f -- "$STATE_TMP" 2>/dev/null || true
    die 4 "E_PERM" "cannot chmod state temp file"
  fi
  if ! mv -f -- "$STATE_TMP" "$STATE_FILE" 2>/dev/null; then
    rm -f -- "$STATE_TMP" 2>/dev/null || true
    die 4 "E_PERM" "cannot replace state file"
  fi
  STATE_TMP=""
}
# check_requirements：检查运行所需命令与 root/sudo 前提；缺命令按 E_INTERNAL(2)，缺 sudo 按 E_PERM(4)。
check_requirements() {
  local cmd
  # 运行时必需命令：curl 探测、flock 防重入、jq 读配置、logger 写状态转换、systemctl 控制单元、date 等基础工具。
  for cmd in curl flock jq logger systemctl date wc head od tr dirname chmod mv rm sleep id; do
    command -v "$cmd" >/dev/null 2>&1 || die 2 "E_INTERNAL" "required command missing: ${cmd}"
  done
  # 非 root 运行必须能通过 sudo 调用 systemctl；这里只检查 sudo 存在，权限由实际调用失败时报告 E_PERM。
  if [[ "$(id -u)" -ne 0 ]]; then
    command -v sudo >/dev/null 2>&1 || die 4 "E_PERM" "non-root run requires sudo with limited systemctl start/stop rights"
  fi
}
# acquire_lock：在 fd 9 上打开 <LOCK_FILE> 并用 flock -n 非阻塞加锁，防同一状态文件并发切换。
acquire_lock() {
  local lock_dir
  lock_dir="$(dirname -- "$LOCK_FILE")"
  # 锁文件存在时须为可写普通文件；不存在时父目录必须可写，否则按 E_PERM(4) 拒绝。
  if [[ -e "$LOCK_FILE" && ( ! -f "$LOCK_FILE" || ! -w "$LOCK_FILE" ) ]]; then
    die 4 "E_PERM" "lock file is not a writable regular file: ${LOCK_FILE}"
  fi
  if [[ ! -e "$LOCK_FILE" && ! -w "$lock_dir" ]]; then
    die 4 "E_PERM" "lock directory is not writable"
  fi
  # 打开锁文件并持有 fd 9；这是 flock -n <LOCK_FILE> 的非阻塞等价 fd 形式。
  exec 9>>"$LOCK_FILE"
  # 已有实例持锁时记录 WARN 并以 0 退出，保持幂等且不干扰正在运行的实例。
  if ! flock -n 9; then
    emit_log "WARN" "lock.busy" 0 "another instance holds lock; exiting without action"
    exit 0
  fi
}
```
条件：见卡头前提；状态文件存在但不可读或非普通文件退出 4，行格式或字段值非法退出 3（`E_VERIFY`）；`<STATE_FILE>` 写入、临时文件或替换失败退出 4（`E_PERM`）；`--dry-run` 时 `save_state` 直接返回且不写文件；锁被其他实例持有时退出 0。
检测/噪声：`load_state`/`check_requirements`/`acquire_lock` 只做本机文件与命令存在性检查，不探测 SOCKS、不调用 `systemctl`；`save_state` 每轮结束后在状态目录产生同目录临时文件并原子替换 `<STATE_FILE>`（0600）；`lock.busy` 为 WARN 级 JSONL 日志；`flock -n` 只影响本机文件锁，不产生网络流量。

### 6. systemctl 受限调用、经 SOCKS 健康探测与切换确认

本段实现 `run_systemctl`、`probe` 与 `confirm_probe`。`run_systemctl` 双重限制动作与单元名，root 直接执行、非 root 用 `sudo -n`，`--dry-run` 只记录计划并返回 0，失败按 root/非 root 把 `SYSTEMCTL_RC` 置为 2 或 4 并写 `systemctl.failed`；`probe` 严格用清单给出的 `curl -fsS --max-time 3 --socks5-hostname 127.0.0.1:<PORT> -o /dev/null -w '%{http_code}' <HEALTH_URL>` 并仅在 204 时返回成功；`confirm_probe` 在启动单元后最多确认 3 次、间隔 1 秒。

```bash
# dns_icmp_failover.sh 第 6/9 段：systemctl 受限调用、经 SOCKS 的健康探测与切换确认
# run_systemctl：只允许对两个已配置单元执行 start/stop；dry-run 只记录计划；失败写 SYSTEMCTL_RC/ERR。
run_systemctl() {
  local action="$1" unit="$2" err
  local -a cmd
  # 双保险：动作只允许 start/stop，单元必须是配置中的主或备单元，防止参数注入到其他服务。
  if [[ "$action" != "start" && "$action" != "stop" ]]; then
    die 1 "E_ARG" "internal error: unsupported systemctl action"
  fi
  if [[ "$unit" != "$DNS_UNIT" && "$unit" != "$ICMP_UNIT" ]]; then
    die 1 "E_ARG" "refusing systemctl on unmanaged unit: ${unit}"
  fi
  # dry-run 不调用 systemctl，只记录计划动作；返回 0 让调用流继续做真实探测确认。
  if [[ "$DRY_RUN" -eq 1 ]]; then
    emit_log "INFO" "systemctl.planned" 0 "dry-run: would run systemctl ${action} ${unit}"
    SYSTEMCTL_RC=0; SYSTEMCTL_ERR=""
    return 0
  fi
  # root 直接调用；非 root 使用 sudo -n 非交互调用，sudoers 应只授权这两个单元的 start/stop。
  if [[ "$(id -u)" -eq 0 ]]; then cmd=(systemctl "$action" "$unit"); else cmd=(sudo -n systemctl "$action" "$unit"); fi
  # 只捕获 stderr 作为错误摘要，stdout 丢弃；不经过 shell 拼接，单元名与动作均为数组参数。
  if err="$("${cmd[@]}" 2>&1 >/dev/null)"; then
    SYSTEMCTL_RC=0; SYSTEMCTL_ERR=""
    return 0
  fi
  # 失败分类：非 root 多因 sudoers 或权限不足归 E_PERM(4)，root 失败归 E_INTERNAL(2)。
  if [[ "$(id -u)" -ne 0 ]]; then SYSTEMCTL_RC=4; else SYSTEMCTL_RC=2; fi
  SYSTEMCTL_ERR="${err//$'\n'/ }"
  emit_log "ERROR" "systemctl.failed" "$SYSTEMCTL_RC" "systemctl ${action} failed for ${unit}" \
    "$( [[ "$SYSTEMCTL_RC" -eq 4 ]] && printf 'E_PERM' || printf 'E_INTERNAL' ): ${SYSTEMCTL_ERR:0:120}"
  return 1
}
# probe：经本地 SOCKS 探测 <HEALTH_URL>，期望 204；设置 PROBE_CODE 并返回 0/1，同时写 probe.result 日志。
probe() {
  local role="$1" port="$2" code="" curl_rc=0 rc level msg err="" extra
  # 严格按清单命令探测：--socks5-hostname 让域名解析在 SOCKS 代理侧完成，--max-time 3 限制等待。
  if code="$(curl -fsS --max-time 3 --socks5-hostname "127.0.0.1:${port}" -o /dev/null -w '%{http_code}' "$HEALTH_URL" 2>/dev/null)"; then
    curl_rc=0
  else
    curl_rc=$?
  fi
  # 只有三位数字才视为 HTTP 状态码；连接失败/超时无状态码时统一记 000。
  PROBE_CODE="${code:-000}"
  [[ "$PROBE_CODE" =~ ^[0-9]{3}$ ]] || PROBE_CODE="000"
  # 结果分类：204 成功；curl 28 超时；其余无码或非 204 按网络/校验失败记录。
  if [[ "$PROBE_CODE" == "204" ]]; then
    rc=0; level="INFO"; msg="probe healthy: role=${role} port=${port} http_code=204 curl_rc=${curl_rc}"
  elif [[ "$curl_rc" -eq 28 ]]; then
    rc=2; level="WARN"; msg="probe failed: role=${role} port=${port} http_code=${PROBE_CODE} curl_rc=${curl_rc}"
    err="E_TIMEOUT: curl max-time 3 exceeded"
  elif [[ "$PROBE_CODE" == "000" ]]; then
    rc=2; level="WARN"; msg="probe failed: role=${role} port=${port} http_code=000 curl_rc=${curl_rc}"
    err="E_NET: socks probe failed"
  else
    rc=3; level="WARN"; msg="probe unhealthy: role=${role} port=${port} http_code=${PROBE_CODE} curl_rc=${curl_rc}"
    err="E_VERIFY: http_code ${PROBE_CODE} (expected 204)"
  fi
  # 扩展字段均为枚举或整数，直接拼入 JSON 不会引入非法字符。
  extra="\"role\":\"${role}\",\"port\":${port},\"http_code\":\"${PROBE_CODE}\",\"curl_rc\":${curl_rc}"
  emit_log "$level" "probe.result" "$rc" "$msg" "$err" "" -1 "$extra"
  [[ "$rc" -eq 0 ]]
}
# confirm_probe：启动单元后最多探测 3 次、间隔 1 秒，全部非 204 才判定不可用；返回 0/1。
confirm_probe() {
  local role="$1" port="$2" attempt
  # 给客户端/隧道进程留出启动时间，避免一次瞬时失败就否定刚启动的备用。
  for ((attempt = 1; attempt <= CONFIRM_ATTEMPTS; attempt++)); do
    if probe "$role" "$port"; then return 0; fi
    # 最后一次失败后不再等待，直接返回不可用。
    if (( attempt < CONFIRM_ATTEMPTS )); then sleep "$CONFIRM_DELAY_SEC"; fi
  done
  return 1
}
```
条件：见卡头前提；`curl` 8.x、`systemctl`、`sudo`（非 root 时）可用；仅对 `<DNS_UNIT>`、`<ICMP_UNIT>` 的 `start`/`stop` 调用；`--dry-run` 不调用 `systemctl`，但 `probe` 仍发真实本地探测；`probe` 在 204 时返回 0，其余返回 1。
检测/噪声：`run_systemctl` 产生 `systemctl`（或 `sudo`）进程与 systemd 单元启停日志，`--dry-run` 只产生 `systemctl.planned`；`probe` 每个角色每次产生一个到 `127.0.0.1:<PORT>` 的本地 TCP 连接经 SOCKS 访问 `<HEALTH_URL>`，并写一条 `probe.result`（含本地端口、HTTP 状态码与 curl 退出码）；确认流程最多 3 次探测，不写响应体。

### 7. 主备切换动作、状态降级与状态转换记录

本段实现 `now_epoch`、`mark_degraded`、`clear_degraded`、`activate_backup` 与 `activate_primary`。切换动作固定为先启动目标单元、确认目标本地 SOCKS 返回 204、再停止原单元；任一步失败只更新尝试时间、写日志与必要的降级标记，不回滚或反复重启；成功时原子更新状态变量与 `<STATE_FILE>`，并只经 `logger` 记录 `state.switch`；降级与恢复同样只经 `logger` 记录。

```bash
# dns_icmp_failover.sh 第 7/9 段：主备切换动作、冷却判断与降级标记
# now_epoch：返回当前 Unix 秒；用于冷却与切换时间戳，无失败分支。
now_epoch() { date +%s; }
# mark_degraded：设置 DEGRADED=1（仅在首次进入时写状态并经 logger 记录），保持 ACTIVE 不变。
mark_degraded() {
  local active="$1" reason="$2"
  # 已经处于降级状态时不重复写状态和 syslog，避免每个探测周期刷日志。
  if [[ "$DEGRADED" -eq 1 ]]; then return 0; fi
  DEGRADED=1
  save_state
  # 降级是状态机转换，只经 logger 记录；ACTIVE 不变符合“双方失败保持现状”。
  log_transition "state.degraded" "active=${active} reason=${reason}"
}
# clear_degraded：双方或当前路径恢复后清除降级标记，并记录恢复转换。
clear_degraded() {
  local active="$1" reason="$2"
  # 仅在从降级恢复时记录，正常状态不重复输出。
  if [[ "$DEGRADED" -ne 1 ]]; then return 0; fi
  DEGRADED=0
  save_state
  log_transition "state.recovered" "active=${active} reason=${reason}"
}
# activate_backup：启动备单元→确认备 SOCKS 返回 204→停止主单元→持久化 ACTIVE=icmp；返回 0/1。
activate_backup() {
  local reason="$1" now
  now="$(now_epoch)"
  # 第一步：启动备用单元；失败只更新尝试时间并告警，不停止当前主单元。
  if ! run_systemctl start "$ICMP_UNIT"; then
    SWITCH_RC="$SYSTEMCTL_RC"; LAST_ATTEMPT="$now"; save_state
    emit_log "ERROR" "switch.failed" "$SYSTEMCTL_RC" "backup start failed; keep active=dns" \
      "E_INTERNAL: start ${ICMP_UNIT} failed" "" -1 '"from":"dns","to":"icmp"'
    return 1
  fi
  # 记录切换尝试；成功切换本身只经 logger，不重复写状态转换 JSONL。
  emit_log "INFO" "switch.attempt" 0 "primary threshold reached; backup started; confirming backup" "" "" -1 '"from":"dns","to":"icmp"'
  # 第二步：确认备用可用。失败时不停主单元、不切状态，标记降级并受冷却期约束重试。
  if ! confirm_probe "icmp" "$ICMP_LOCAL_PORT"; then
    SWITCH_RC=2; LAST_ATTEMPT="$now"; save_state
    emit_log "ERROR" "switch.verify_failed" 2 "backup probe failed; keep active=dns" "E_NET: backup did not return 204" "" -1 '"from":"dns","to":"icmp"'
    mark_degraded "dns" "backup_unusable"
    return 1
  fi
  # 第三步：确认备用可用后才停止主单元；停止失败仍保持 ACTIVE=dns，等待冷却期后再尝试。
  if ! run_systemctl stop "$DNS_UNIT"; then
    SWITCH_RC="$SYSTEMCTL_RC"; LAST_ATTEMPT="$now"; save_state
    emit_log "ERROR" "switch.failed" "$SYSTEMCTL_RC" "primary stop failed; keep active=dns" \
      "E_INTERNAL: stop ${DNS_UNIT} failed" "" -1 '"from":"dns","to":"icmp"'
    return 1
  fi
  # 第四步：原子更新状态机并写状态文件；状态转换只通过 logger 记录。
  ACTIVE="icmp"; FAIL_COUNT=0; RECOVER_COUNT=0
  LAST_SWITCH="$now"; LAST_ATTEMPT="$now"; DEGRADED=0
  save_state
  log_transition "state.switch" "from=dns to=icmp reason=${reason}"
  return 0
}
# activate_primary：主隧道恢复后启动主单元→确认主 SOCKS 204→停止备单元→持久化 ACTIVE=dns；返回 0/1。
activate_primary() {
  local reason="$1" now
  now="$(now_epoch)"
  # 第一步：启动主单元；失败保持 ACTIVE=icmp，冷却期后再试，不重启备单元。
  if ! run_systemctl start "$DNS_UNIT"; then
    SWITCH_RC="$SYSTEMCTL_RC"; LAST_ATTEMPT="$now"; save_state
    emit_log "ERROR" "switch.failed" "$SYSTEMCTL_RC" "primary start failed; keep active=icmp" \
      "E_INTERNAL: start ${DNS_UNIT} failed" "" -1 '"from":"icmp","to":"dns"'
    return 1
  fi
  emit_log "INFO" "switch.attempt" 0 "primary recovered; primary started; confirming primary" "" "" -1 '"from":"icmp","to":"dns"'
  # 第二步：确认主隧道可用；失败则清零恢复计数，主隧道仍需重新连续达标。
  if ! confirm_probe "dns" "$DNS_LOCAL_PORT"; then
    SWITCH_RC=2; RECOVER_COUNT=0; LAST_ATTEMPT="$now"; save_state
    emit_log "ERROR" "switch.verify_failed" 2 "primary probe failed; keep active=icmp" "E_NET: primary did not return 204" "" -1 '"from":"icmp","to":"dns"'
    return 1
  fi
  # 第三步：确认主隧道可用后才停止备用单元；停止失败仍保持 ACTIVE=icmp。
  if ! run_systemctl stop "$ICMP_UNIT"; then
    SWITCH_RC="$SYSTEMCTL_RC"; LAST_ATTEMPT="$now"; save_state
    emit_log "ERROR" "switch.failed" "$SYSTEMCTL_RC" "backup stop failed; keep active=icmp" \
      "E_INTERNAL: stop ${ICMP_UNIT} failed" "" -1 '"from":"icmp","to":"dns"'
    return 1
  fi
  # 第四步：原子更新状态机并写状态文件；切回同样只经 logger 记录状态转换。
  ACTIVE="dns"; FAIL_COUNT=0; RECOVER_COUNT=0
  LAST_SWITCH="$now"; LAST_ATTEMPT="$now"; DEGRADED=0
  save_state
  log_transition "state.switch" "from=icmp to=dns reason=${reason}"
  return 0
}
```
条件：见卡头前提；`systemctl` 权限不足或失败时 `SYSTEMCTL_RC` 为 2/4 并返回 1，不抛异常中断守护；确认失败保持 `ACTIVE` 不变并设置冷却；`--dry-run` 下 `save_state` 不落盘、`systemctl` 只记计划，因此目标端口未启动时确认会失败。
检测/噪声：每次切换尝试产生 `switch.attempt`、若干 `probe.result`，失败时产生 `switch.verify_failed` 或 `switch.failed`/`systemctl.failed`；成功切换产生 systemd 的 `Started`/`Stopped` 单元日志与 syslog 标签 `cskf-tunnel-switch` 的 `state.switch from=... to=...`；降级/恢复分别产生 `state.degraded`/`state.recovered`；不产生 JSONL 状态转换重复行。

### 8. 单轮状态机决策

本段实现 `run_cycle`：先按当前 `ACTIVE` 分支探测；主隧道活跃时统计连续失败、检查阈值与冷却后调用 `activate_backup`；备用活跃时同时探测主备，主隧道连续恢复达到阈值并满足冷却后调用 `activate_primary`；双方都失败时只保持现状、保存状态并标记降级，不执行任何 `systemctl`，最后把本轮结果写入 `CYCLE_RC` 供 `--once` 返回。

```bash
# dns_icmp_failover.sh 第 8/9 段：单轮状态机决策
# run_cycle：执行一轮探测与状态机决策，更新全局状态并写 <STATE_FILE>；设置 CYCLE_RC（0/2/4）供 --once 使用。
# 失败分支：状态文件写入失败由 save_state 以 E_PERM(4) 退出；切换失败不退出守护，只记日志与冷却。
run_cycle() {
  local now
  now="$(now_epoch)"
  CYCLE_RC=0; SWITCH_RC=0
  # 分支 A：当前主隧道（DNS）活跃。
  if [[ "$ACTIVE" == "dns" ]]; then
    # 主隧道探测成功：清零连续失败计数并解除降级标记。
    if probe "dns" "$DNS_LOCAL_PORT"; then
      FAIL_COUNT=0; RECOVER_COUNT=0
      if [[ "$DEGRADED" -eq 1 ]]; then
        clear_degraded "dns" "primary_healthy"
      else
        save_state
      fi
      CYCLE_RC=0
      return 0
    fi
    # 主隧道非 204：累计连续失败次数，清零恢复计数；未达阈值时继续观察。
    FAIL_COUNT=$((FAIL_COUNT + 1))
    (( FAIL_COUNT > MAX_COUNT )) && FAIL_COUNT="$MAX_COUNT"
    RECOVER_COUNT=0
    if (( FAIL_COUNT < FAIL_THRESHOLD )); then
      save_state
      emit_log "WARN" "cycle.wait" 2 "primary failures below threshold: count=${FAIL_COUNT}/${FAIL_THRESHOLD}" \
        "E_NET: primary probe failed"
      CYCLE_RC=2
      return 0
    fi
    # 达到失败阈值后还要满足切换冷却期，避免刚切换或失败尝试后立即重试。
    if (( now - LAST_ATTEMPT < COOLDOWN_SEC )); then
      save_state
      emit_log "INFO" "cycle.cooldown" 2 "primary failed but switch suppressed by cooldown (remaining=$((COOLDOWN_SEC - (now - LAST_ATTEMPT)))s)" \
        "E_NET: cooldown active"
      CYCLE_RC=2
      return 0
    fi
    # 启动备用、确认可用再停主单元；成功则 ACTIVE 已变为 icmp，失败按 SWITCH_RC 返回 2 或 4。
    if activate_backup "primary_failed"; then CYCLE_RC=0; else CYCLE_RC="$SWITCH_RC"; [[ "$CYCLE_RC" -eq 0 ]] && CYCLE_RC=2; fi
    return 0
  fi
  # 分支 B：当前备用隧道（ICMP）活跃，需要同时检查主隧道恢复情况与备用自身健康。
  local dns_ok=0 icmp_ok=0
  if probe "dns" "$DNS_LOCAL_PORT"; then dns_ok=1; fi
  if probe "icmp" "$ICMP_LOCAL_PORT"; then icmp_ok=1; fi
  # 只有主隧道连续探测成功才累加恢复计数；任一次失败立即清零，确保“连续恢复”。
  if [[ "$dns_ok" -eq 1 ]]; then
    RECOVER_COUNT=$((RECOVER_COUNT + 1))
    (( RECOVER_COUNT > MAX_COUNT )) && RECOVER_COUNT="$MAX_COUNT"
  else
    RECOVER_COUNT=0
  fi
  # 双方都失败：保持现状与当前 ACTIVE，不执行 start/stop，也不来回重启；只标记降级并告警。
  if [[ "$icmp_ok" -eq 0 && "$dns_ok" -eq 0 ]]; then
    save_state
    mark_degraded "icmp" "both_unhealthy"
    CYCLE_RC=2
    return 0
  fi
  # 备隧道不健康但主隧道已恢复：仍按恢复阈值与冷却期切回，不提前动作；此处记录告警。
  if [[ "$icmp_ok" -eq 0 && "$dns_ok" -eq 1 ]]; then
    emit_log "WARN" "backup.unhealthy" 2 "active icmp unhealthy while primary is recovering" \
      "E_NET: backup probe failed"
  fi
  # 当前备用健康且此前处于降级：清除降级状态。
  if [[ "$icmp_ok" -eq 1 && "$DEGRADED" -eq 1 ]]; then
    clear_degraded "icmp" "both_healthy"
  fi
  # 主隧道连续恢复达到阈值后，仍需同时满足距上次切换与上次尝试的冷却期才切回。
  if [[ "$dns_ok" -eq 1 ]] && (( RECOVER_COUNT >= RECOVER_THRESHOLD )); then
    if (( now - LAST_SWITCH < COOLDOWN_SEC || now - LAST_ATTEMPT < COOLDOWN_SEC )); then
      save_state
      if [[ "$icmp_ok" -eq 1 ]]; then CYCLE_RC=0; else CYCLE_RC=2; fi
      emit_log "INFO" "cycle.cooldown" "$CYCLE_RC" "primary recovered but switch-back suppressed by cooldown" \
        "E_NET: cooldown active"
      return 0
    fi
    # 启动主单元→确认主 SOCKS 204→停止备单元；成功则 ACTIVE 变为 dns，失败按 SWITCH_RC 返回 2 或 4。
    if activate_primary "primary_recovered"; then CYCLE_RC=0; else CYCLE_RC="$SWITCH_RC"; [[ "$CYCLE_RC" -eq 0 ]] && CYCLE_RC=2; fi
    return 0
  fi
  # 未达到切回条件：保存计数与时间戳，当前备用健康则本轮成功，否则记为不健康。
  save_state
  if [[ "$icmp_ok" -eq 1 ]]; then CYCLE_RC=0; else CYCLE_RC=2; fi
  return 0
}
```
条件：见卡头前提；状态文件写失败退出 4；`--dry-run` 时 `save_state` 无效、`systemctl` 只记计划，因此目标端口未启动时确认失败；`--once` 下 `CYCLE_RC` 为 0 表示健康或切换完成，2 表示不健康/确认或动作失败，4 表示 `systemctl` 权限失败；守护循环中不因健康失败退出。
检测/噪声：每轮产生 1 个（主活跃）或 2 个（备活跃）`probe.result`；未达阈值产生 `cycle.wait`，冷却抑制产生 `cycle.cooldown`，备活跃且主恢复产生 `backup.unhealthy`；切换只经 `activate_*` 触发 systemd 单元启停与 logger 状态转换；双方失败时无 `systemctl` 进程、只保存状态并经 `logger` 产生一次 `state.degraded`。

### 9. 抖动休眠、只读自检、信号处理与 main 入口

本段实现 `compute_sleep_seconds`、`interruptible_sleep`、`on_signal`、`run_selftest` 与 `main`。每轮休眠在 `<CHECK_INTERVAL>` 的 ±20% 内随机取整且至少 1 秒；TERM/INT 只置停止标志，由主循环在当前轮结束后退出；`--selftest` 只读校验并输出摘要，正式模式读取状态、加锁后按 `--once` 或守护循环运行。

```bash
# dns_icmp_failover.sh 第 9/9 段：抖动休眠、只读自检、信号处理与 main 入口
# compute_sleep_seconds：计算本轮休眠秒数=CHECK_INTERVAL±20%（至少 1 秒）；输出整数，无失败分支。
compute_sleep_seconds() {
  local base="$CHECK_INTERVAL" delta max_delta secs
  # 最大抖动幅度为基准间隔的 20%，至少 1 秒，避免短间隔时抖动恒为 0。
  max_delta=$(( base * JITTER_PERCENT / 100 ))
  (( max_delta < 1 )) && max_delta=1
  # $RANDOM 范围 0..32767；映射到 [-max_delta, +max_delta] 的整数偏移。
  delta=$(( RANDOM % (2 * max_delta + 1) - max_delta ))
  secs=$(( base + delta ))
  # 保证休眠至少 1 秒，防止负偏移在极小间隔下产生 0 或负数。
  (( secs < 1 )) && secs=1
  printf '%s' "$secs"
}
# interruptible_sleep：可被 TERM/INT 中断的休眠；信号到来时终止 sleep 子进程并尽快返回。
interruptible_sleep() {
  local secs="$1" rc=0
  # 后台启动 sleep 并记录 PID，等待期间收到信号会打断 wait。
  sleep "$secs" &
  SLEEP_PID=$!
  wait "$SLEEP_PID" 2>/dev/null || rc=$?
  # wait 被信号打断时清理仍存活的 sleep，避免退出后残留子进程。
  if (( rc > 128 )); then kill "$SLEEP_PID" 2>/dev/null || true; fi
  SLEEP_PID=""
  return 0
}
# on_signal：TERM/INT 只置停止标志，由主循环完成当前轮后优雅退出；不直接调用 systemctl。
on_signal() {
  STOP_REQUESTED=1
}
# run_selftest：只读校验配置、依赖与状态文件，不探测、不调用 systemctl、不写状态/日志文件；成功返回 0。
run_selftest() {
  local summary
  # 读取状态文件只做格式校验（不存在视为初始状态）；该调用不写文件。
  load_state
  # 输出关键配置摘要，便于操作者核对占位符替换与端口/阈值是否符合靶场。
  summary="selftest ok: dns_unit=${DNS_UNIT} icmp_unit=${ICMP_UNIT} dns_port=${DNS_LOCAL_PORT} icmp_port=${ICMP_LOCAL_PORT} check_interval=${CHECK_INTERVAL} fail_threshold=${FAIL_THRESHOLD} recover_threshold=${RECOVER_THRESHOLD} cooldown_sec=${COOLDOWN_SEC} active=${ACTIVE} degraded=${DEGRADED} no_actions=1"
  printf '%s\n' "$summary"
  emit_log "INFO" "selftest.ok" 0 "read-only configuration and state check passed"
  return 0
}
# main：程序入口；解析参数→检查依赖→加载配置→自检或加锁运行→按模式退出。
main() {
  # 先解析命令行；--help 不检查依赖、不读配置，直接输出用法并返回 0。
  parse_args "$@"
  if [[ "$HELP" -eq 1 ]]; then usage; exit 0; fi
  # 依赖检查先于配置读取，因为 JSON 读取依赖 jq。
  check_requirements
  # 读取/合并/校验四层配置并初始化日志；失败由 die 按退出码退出。
  load_config
  # 自检模式：读状态但不写状态、不加锁、不探测、不操作 systemd。
  if [[ "$SELFTEST" -eq 1 ]]; then
    run_selftest
    exit 0
  fi
  # 正式模式：读取状态文件（格式错误按 E_VERIFY 退出），然后获取单实例锁。
  load_state
  acquire_lock
  # 信号只置标志，主循环在当前轮结束后优雅退出。
  trap on_signal TERM INT
  # --once：执行一轮并按 CYCLE_RC 退出，适合靶场验证与脚本编排。
  if [[ "$ONCE" -eq 1 ]]; then
    run_cycle
    exit "$CYCLE_RC"
  fi
  # 守护循环：每轮决策后将状态写入 <STATE_FILE>，再按抖动后的间隔休眠；停止信号到达即退出。
  while [[ "$STOP_REQUESTED" -eq 0 ]]; do
    run_cycle
    if [[ "$STOP_REQUESTED" -eq 1 ]]; then break; fi
    interruptible_sleep "$(compute_sleep_seconds)"
  done
  emit_log "INFO" "daemon.stop" 0 "daemon stopped by signal"
  exit 0
}
# 脚本以 main 作为唯一入口；所有函数在解析前已定义，按源码顺序直接执行。
main "$@"
```
条件：见卡头前提；`--selftest` 不探测、不加锁、不写状态/日志文件，日志强制写 stderr；正式模式加锁失败退出 0；`--once` 以 `CYCLE_RC` 退出（0/2/4）；守护模式收到 TERM/INT 在当前轮与休眠中断后退出 0。
检测/噪声：`--selftest` 只产生 stderr 上 `config.loaded` 与 `selftest.ok` JSONL 行，不产生 `curl`、`flock` 锁定或 systemd 事件；正式守护每轮 `probe` 产生本地 SOCKS 连接，休眠时长在 `<CHECK_INTERVAL>` 的 ±20% 内随机；退出时产生 `daemon.stop`；状态文件每轮原子替换，权限保持 0600。

## 预期行为与失败分支

| 情况 | 脚本行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不检查依赖、不读配置、不探测 | 0 | `E_OK` |
| `--selftest` | 校验四层合并、阈值参数、父目录与状态文件格式；日志写 stderr，输出 `selftest ok: ... no_actions=1`；不探测、不调用 `systemctl`、不加锁、不写状态/日志文件 | 0 | `E_OK`（`config.loaded`/`selftest.ok`） |
| 主隧道持续返回 204 | `FAIL_COUNT=0`、`RECOVER_COUNT=0`，保存状态，无 `systemctl` 调用 | `--once` 为 0 | `probe.result` `rc=0` |
| 主隧道非 204 但未达 `<FAIL_THRESHOLD>` | `FAIL_COUNT` 递增，保存状态并写 `cycle.wait` WARN；仍保持 `ACTIVE=dns` | `--once` 为 2 | `cycle.wait`（`E_NET`） |
| 主隧道连续 `<FAIL_THRESHOLD>` 次非 204 且过冷却 | `systemctl start <ICMP_UNIT>` → `confirm_probe` 确认 204 → `systemctl stop <DNS_UNIT>` → `ACTIVE=icmp` 并保存状态；仅 `logger` 记 `state.switch` | 成功为 0，失败为 2/4 | `switch.attempt`/`probe.result`；失败为 `switch.verify_failed`/`switch.failed`/`systemctl.failed` |
| 备用启动后确认探测全部非 204 | 不停主单元、不切 `ACTIVE`；`LAST_ATTEMPT=now`，`DEGRADED=1`，`logger` 记 `state.degraded`；冷却期内不重试 | `--once` 为 2 | `switch.verify_failed`（`E_NET`）、`state.degraded` |
| 备用活跃、主隧道连续 `<RECOVER_THRESHOLD>` 次 204 且冷却结束 | `systemctl start <DNS_UNIT>` → `confirm_probe` 确认主 204 → `systemctl stop <ICMP_UNIT>` → `ACTIVE=dns`；仅 `logger` 记 `state.switch` | 成功为 0，失败为 2/4 | `switch.attempt`/`probe.result`；失败同上 |
| 备用活跃时双方都非 204 | 保持 `ACTIVE=icmp`，不执行任何 `systemctl`；保存状态、`DEGRADED=1`，只记录一次 `state.degraded` 告警，不反复重启 | `--once` 为 2 | `state.degraded`（JSONL 侧为 `probe.result` WARN） |
| 主隧道已恢复但冷却期未到 | 保存状态并写 `cycle.cooldown`，不启动主单元；当前备用健康时 `--once` 仍为 0，否则为 2 | 0 或 2 | `cycle.cooldown` |
| 非 root 缺 `sudo` 或 sudoers 未授权 `systemctl` | 缺 `sudo` 启动时退出 4；调用失败时记 `systemctl.failed`（`rc=4`），守护循环保持原状态并等冷却；`--once` 返回 4 | 4 | `E_PERM`（`systemctl.failed`/`fatal`） |
| 已被其他实例持锁 | `flock -n` 失败，记 `lock.busy` WARN 后退出，不改状态、不探测 | 0 | `lock.busy` |
| 显式 `--config`/`CSKF_CONFIG` 不存在或不可读 | 不存在按 `E_ARG`，不可读按 `E_PERM`；默认路径不存在则跳过文件层 | 1 或 4 | `E_ARG` / `E_PERM`（`fatal`） |
| JSON 语法错误、BOM、超过 1 MiB、顶层非对象 | 在读取阶段拒绝，不产生探测与 systemd 操作 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型错误（端口为字符串、阈值为小数等） | 读取阶段按 `E_VERIFY` 拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 单元名/端口/URL/阈值/路径格式非法或为同一值 | 合并后校验失败，不探测、不加锁 | 1 | `E_ARG`（`fatal`） |
| `<STATE_FILE>` 行缺少 `=`、`ACTIVE` 非 `dns/icmp` 或计数非数字 | 拒绝运行，不覆盖损坏状态文件 | 3 | `E_VERIFY`（`fatal`） |
| `<STATE_FILE>`/`<LOCK_FILE>`/`<LOG_FILE>` 权限或父目录问题 | 父目录缺失按 `E_ARG`；打开/写入/chmod/替换被拒按 `E_PERM` | 1 或 4 | `E_ARG` / `E_PERM`（`fatal`） |
| 守护模式收到 TERM/INT | 停止新循环，中断 `sleep` 后退出并记 `daemon.stop`；不主动停止两个隧道单元 | 0 | `daemon.stop` |

## 对应检测观测

以下观测点按库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（第 2.1 节 DNS 隧道、第 3 节规则方向与关联建议）与 [网络检测与协议日志映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)（T1071.004 行）整理；本卡只做文档核对，未在实机采集，规则名与阈值**写卡时回填**。

- **systemd 单元启停成对出现并伴随健康探测失败**：成功切换在 systemd journal 中留下 `Started <ICMP_UNIT>`、随后 `Stopped <DNS_UNIT>`（或反向的 `Started <DNS_UNIT>`、`Stopped <ICMP_UNIT>`），时间上与 `curl` 经本地 SOCKS 的失败/恢复、脚本 `<LOG_FILE>` 中的 `probe.result` 非 204/204 对齐。观测面：`journalctl -u <DNS_UNIT> -u <ICMP_UNIT>` 的 `MESSAGE`/`_SYSTEMD_UNIT`/`SYSLOG_IDENTIFIER`，`systemd` 审计或 `auditd` 的 `execve` 参数中的 `systemctl start|stop <UNIT>` 与 `sudo -n`，以及 `cskf-tunnel-switch` 的 `state.switch`/`state.degraded`。误报条件：运维手工按计划启停、单元自身 `Restart=` 重启、开关机流程；区分点是本脚本不调用 `restart`、不在双方失败时起停，且成对动作紧跟失败阈值。若看到冷却期（`<COOLDOWN_SEC>`）内重复启停、非成对顺序（先停原单元再起目标）或对第三个单元执行 `systemctl`，应视为异常脚本或人工操作。规则名与阈值**写卡时回填**。
- **DNS 隧道特征（T1071.004）**：DNS 主隧道客户端通常以固定或近似固定周期（受 `<CHECK_INTERVAL>` 影响为数十秒量级）发出长随机标签查询，常见 `TXT`/`NULL` 查询类型；在 Zeek `dns.log` 中看 `query` 长度与标签熵、`qtype_name`（`TXT`/`NULL`）、唯一子域数量、同一后缀的查询频率与 `rcode_name` 比例；解析器日志、出口 DNS 白名单日志与主机 `systemd-resolved`/`named` 日志可补充。误报来自 DoH/DoT 解析器、CDN 随机子域、DNSSEC 与邮件验证记录；需要把域名后缀限定为自有 `.test` 权威域或观察异常长标签+固定周期组合。注意 UDP/53 仅见查询名，TXT/NULL 的应答内容未必完整落盘；检测应以请求侧结构与时间基线为主，并把「主隧道 DNS 突发消失、ICMP 突发出现」作为切换旁证。
- **ICMP 隧道特征（T1095）**：备隧道客户端通常使用 ICMP Echo Request/Reply 承载数据，特征为大于常见 56/64 字节的固定或半固定载荷、载荷高熵、固定间隔与成对 Echo；抓包（`tcpdump -ni <IFACE> icmp`，仅在隔离靶场）与防火墙/NetFlow 日志可看 ICMP type/code、长度、间隔与源目的。误报来自 `ping` 监控、PMTU 发现（Type 3/4）、VPN 与网络设备心跳；Echo 载荷长度异常且持续周期出现、载荷不可打印或与 DNS 切换时间重合时才具区分度。加密/压缩载荷的内容不可直接解读，检测依赖大小、间隔、目标白名单与主机进程关联。
- **同一主机 DNS/ICMP 突发流量切换**：把 DNS 查询速率/字节数与 ICMP Echo 速率/字节数按 1–5 分钟窗口聚合，观察同一主机在 `<COOLDOWN_SEC>` 附近出现「DNS 流量骤降 + ICMP 大载荷 Echo 骤升」或反向的替代关系；与 `cskf-tunnel-switch` 的 syslog `state.switch` 时间戳、两个单元的 systemd 启停时间对齐，可形成高置信链。仅看单一协议会漏掉「先切后查」或 DNS 被 resolver 缓存掩盖的情况；跨日志关联需要主机标识、时间同步（UTC）与进程/单元字段，建议保留 NAT/代理侧日志与抓包时间对应。关联规则与窗口阈值**写卡时回填**。
- **切换日志状态机**：syslog 中固定标签 `cskf-tunnel-switch` 的转换序列应为 `state.switch from=dns to=icmp`（主失败切换）、`state.switch from=icmp to=dns`（恢复切回）、`state.degraded active=...`（双方失败/确认失败）与 `state.recovered active=...`；`<LOG_FILE>` 中对应 `probe.result`、`switch.attempt`、`switch.verify_failed`、`switch.failed`、`cycle.wait`、`cycle.cooldown`、`systemctl.failed`。正常基线：不出现冷却期内的连续 `state.switch`，`state.degraded` 只在前一次非降级时出现，恢复后先 `state.recovered` 再允许下一次 `state.switch`。主机本地日志可被 root 或同一权限用户篡改，检测应把 JSONL 与 syslog 转发到独立采集端并保留 `<STATE_FILE>` 的变更审计；状态转换日志不含凭据与载荷，日志缺失本身可作为可疑点。具体规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1008`（Fallback Channels，<https://attack.mitre.org/techniques/T1008/>；主备通道切换）、`T1071.004`（Application Layer Protocol: DNS，<https://attack.mitre.org/techniques/T1071/004/>；DNS 隧道查询特征）、`T1095`（Non-Application Layer Protocol，<https://attack.mitre.org/techniques/T1095/>；ICMP 隧道载荷特征），对应库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [网络检测与协议日志映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)；本卡专属规则映射条目与规则名**写卡时回填**。

## 清理与回滚

- **停止守护与回滚到初始主隧道**：先向运行中的 `dns_icmp_failover.sh` 发送 TERM/INT 并确认退出（守护只置停止标志，不自动停单元）；如处于备用状态，由维护者执行 `systemctl start <DNS_UNIT>` 并确认 `127.0.0.1:<DNS_LOCAL_PORT>` 探测返回 204，再执行 `systemctl stop <ICMP_UNIT>`；随后删除 `<STATE_FILE>`（脚本下次以 `ACTIVE=dns` 的初始状态启动）或保留备份后移除；`<LOCK_FILE>`、`<LOG_FILE>` 在确认无进程占用后删除或归档到受控位置，归档前按脱敏规则核对不含响应体与凭据。
- **移除靶场单元与 sudoers**：仅在自有测试主机上执行；停止并禁用测试单元 `systemctl disable --now <DNS_UNIT> <ICMP_UNIT>`，备份后删除 `/etc/systemd/system/<DNS_UNIT>`、`<ICMP_UNIT>` 及对应 drop-in，执行 `systemctl daemon-reload` 并 `systemctl reset-failed`；删除仅为这两个单元授权的 sudoers 临时片段（用 `visudo -c` 校验未被破坏，且 `sudo -n systemctl restart <DNS_UNIT>` 应失败）。复验 `systemctl list-units --all | grep -E '<DNS_UNIT>|<ICMP_UNIT>'` 无残留活动单元，`ss -lntp` 中 `127.0.0.1:<DNS_LOCAL_PORT>`、`127.0.0.1:<ICMP_LOCAL_PORT>` 不再监听。
- **清理测试端点、DNS 区域与网络白名单**：停止自建返回 204 的健康检查服务与测试 DNS 权威服务，删除 `.test` 测试区域记录、测试证书/私钥与临时配置；恢复防火墙/出口白名单到测试前基线，确认只收回为本靶场添加的 DNS/ICMP 规则；清理抓包（`tcpdump` pcap）、syslog/journald 导出副本与 `work/<批次>/<任务>/` 中的临时归档，仓库只保留本卡 Markdown。
- **清除环境变量与复验**：在新 shell 中确认 `env | grep '^CSKF_'` 无输出；删除临时 `cskf.json` 或将其恢复到无真实路径/端口/域名的占位模板；重新拼合脚本后运行 `jq -e . cskf.json >/dev/null && bash -n dns_icmp_failover.sh`，再运行 `bash dns_icmp_failover.sh --config ./cskf.json --selftest` 应输出 `selftest ok:` 且退出 0；核对 `--selftest` 未创建 `<STATE_FILE>`、`<LOCK_FILE>`、`<LOG_FILE>`，确认回滚后 `log_file` 未被写入。若曾强制改过状态文件，按备份恢复并复验 `ACTIVE` 与两端 SOCKS 探测结果一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元、收尾四节与写入边界）、[写作规范](../../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符四层注入、JSON Lines 字段、退出码 0–4 与错误短码、分段与注释规则）。
- [RED-C2X-HANDOFF.md](../../../../../../RED-C2X-HANDOFF.md)（R-C2X-110 需求行：Bash 守护脚本、`flock -n`、`probe()`、阈值与冷却、双方失败保持现状、状态文件与 logger 约定）；本次按限制只写本卡文件，未修改 README、交接清单或其他文件。
- 同目录隧道封装参考卡：[frp 隧道与系统服务封装](frp隧道与系统服务封装.md)（R-C2X-103）、[Chisel 封装与认证配置](Chisel封装与认证配置.md)（R-C2X-105）、[Cloudflare Tunnel 与访问策略](CloudflareTunnel与访问策略.md)（R-C2X-104）；DNS 隧道机制与编码参考 [DNS与DoH隧道](../channel/DNS与DoH隧道.md)、[DNS权威服务端编解码](../transport/DNS权威服务端编解码.md)。
- 检测映射与背景：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[C2 流量与协议特征机制与源码拆解](../../C2流量与协议特征/机制与源码拆解.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

### 官方文档与标准（按公开手册静态核对，取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| GNU Bash Manual（Shell Builtins、Arithmetic、Arrays、Job Control） | Free Software Foundation | <https://www.gnu.org/software/bash/manual/> | Bash 5.x（按 D02 基线 5.x，未联网核对最新版本页） | GPL-3.0-or-later |
| curl man page（`--socks5-hostname`、`-f`、`--max-time`、`-w`） | curl project | <https://curl.se/docs/manpage.html> | curl 8.x（按 D02 基线，核对时官方最新 8.24.0） | curl 许可（MIT/X 衍生） |
| flock(1) — manage file locks from shell scripts | util-linux project | <https://man7.org/linux/man-pages/man1/flock.1.html> | util-linux 2.37+（按 D02 基线） | man 页许可见页面；util-linux GPL-2.0 |
| systemctl(1) 与 systemd.service(5) | systemd project | <https://www.freedesktop.org/software/systemd/man/latest/systemctl.html> ；<https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html> | systemd 245+（按 D02 基线） | LGPL-2.1-or-later |
| logger(1) — enter messages into the system log | util-linux project | <https://man7.org/linux/man-pages/man1/logger.1.html> | util-linux 2.37+（按 D02 基线） | man 页许可见页面；util-linux GPL-2.0 |
| jq Manual（`-e`、`--arg`、`type`、`has`） | jqlang | <https://jqlang.github.io/jq/manual/> | jq 1.7+（按 D02 基线） | MIT |
| RFC 8259 — The JavaScript Object Notation (JSON) Data Interchange Format | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc8259> | STD 90，2017-12 | IETF Trust 文档许可 |
| MITRE ATT&CK：T1008 Fallback Channels；T1071.004 DNS；T1095 Non-Application Layer Protocol | The MITRE Corporation | <https://attack.mitre.org/techniques/T1008/> ；<https://attack.mitre.org/techniques/T1071/004/> ；<https://attack.mitre.org/techniques/T1095/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 Bash 脚本为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Bash、curl、util-linux、systemd、jq、RFC、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方材料未并入本卡源码。文中不包含真实域名、公网 IP、令牌、凭据、密钥与真实主机信息；示例中的 `127.0.0.1`、端口、`.test` 域名、路径与日志内容均为隔离靶场占位或虚构示意，测试后按清理与回滚步骤删除。
取得日期：2026-12-23。


