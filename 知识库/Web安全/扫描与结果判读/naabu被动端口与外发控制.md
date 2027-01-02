# naabu 被动端口与外发控制（R-KALI-690）

- 服务：naabu 被动端口查询、PTR 反查与云上传/更新外发控制 ｜ 端口：不适用（被动 API/DNS）；主动扫描端口由 `-p` 指定 ｜ 动作：健康检查、Shodan InternetDB 被动端口、输入 IP 的 PTR 反查、离线禁用 PDCP 与更新检查 ｜ 工具：`naabu`（v2.8.0） ｜ 适用系统与版本：Linux x86-64；naabu v2.8.0（tag `v2.8.0`，提交 `aab9daa2`） ｜ 前提：仅对书面授权目标；`-passive` 走 Shodan InternetDB 外部 API、不向目标发包但会泄露查询 IP；`-rev-ptr` 走 DNS；`-auth` 默认 true 可能触发 PDCP 凭据检查，离线须显式 `-auth=false -duc`；`-pd` 才上传 ｜ 占位符：`<TARGET_IP>`、`<OUT>` ｜ 证据状态：文档核对

## 健康检查与外发基线

`naabu -hc -auth=false -duc`
条件：首次部署或结果异常，需要检查权限、配置读写与 IPv4/IPv6 TCP/UDP 外联时使用；会连接 `scanme.sh`。
作用：`-hc` 输出 `Privileged/NET_RAW`、配置文件读写、TCP/UDP IPv4/IPv6 到 `scanme.sh` 的连通性；`-auth=false` 阻止默认 PDCP 凭据检查，`-duc` 禁用更新检查；健康检查仍以 0 退出，需读文本。

## 被动端口与 PTR

`naabu -host <TARGET_IP> -passive -silent -auth=false -duc -o <OUT>/passive.txt`
条件：只需要 Shodan InternetDB 的被动端口、不向目标发包时使用；查询 IP 会发给第三方 API，需评估授权与隐私。
作用：`-passive` 自动启用 stream，向 InternetDB 发 HTTP GET 并输出端口；这些端口是第三方历史数据，未经验证，不代表当前真实开放；`-silent` 只输出结果。

`naabu -host <TARGET_IP> -rev-ptr -silent -auth=false -duc -o <OUT>/ptr.txt`
条件：输入是 IP、需要附加 PTR 主机名时使用；`-rev-ptr` 只在非 stream 模式生效。
作用：对 IP 做 PTR 查询并作为 hostname metadata，同时仍会执行主动端口扫描；`-passive` 会自动 stream，此时 `-rev-ptr` 被跳过，不能把两者组合当作“只反查”。

## 预期输出与失败分支

- `-auth` 默认是 true，naabu 在 `-hc` 之前就会尝试 PDCP 凭据检查；离线/隔离环境应显式 `-auth=false`，否则可能等待交互或访问云端。`-auth` 是凭据配置/校验，不是上传开关。
- `-pd`/`-dashboard` 才会把结果上传到 ProjectDiscovery Cloud；`-duc` 只禁用更新检查，不关闭 PDCP；离线时不要加 `-pd`，并用 `-auth=false -duc`。
- `-hc` 会对 `scanme.sh` 做 TCP 80、UDP 53/80 的 IPv4/IPv6 连接；`Ko` 只说明本机出站/权限/配置问题，不代表目标不可达；健康检查失败仍以 0 退出。
- `-passive` 不向 `<TARGET_IP>` 发包，但会把 IP 发给 Shodan InternetDB；数据可能过期、缺少非 TCP 端口或只覆盖 Shodan 可见范围，不能当作实测开放端口。
- `-passive` 自动开启 stream，而 stream 禁用 `-resume`、`-nmap`、重试/打乱等；active stream 还禁用 `-verify`，但 passive + `-verify` 是例外（见下条）。`-passive -resume` 会报 `resume not supported in stream active mode`。
- `-passive -verify` 不是纯被动：`-verify` 会对被动端口做 TCP 连接验证，重新向目标发包；需要保持零目标流量时不要加 `-verify`。
- `-rev-ptr` 在 stream/passive 下被跳过；普通模式下它会先做 DNS PTR 查询，然后仍执行端口扫描。PTR 结果只说明历史/当前 DNS 名称，不是端口开放证据。
- `-stream`（active）会禁用 resume、nmap、verify、重试与 shuffling；需要续扫/验证的主动扫描批次不要用 stream。passive 强制 stream，但 `-verify` 可在 passive 下开启并转为主动验证。
- `-mp` 会在本机暴露 metrics HTTP 端点（默认 63636），不是扫描参数；不需要监控时不要开，避免额外本地监听。
- `-silent` 会隐藏错误/警告；排障时去掉，或同时保存 stderr。

## 对应检测观测

- `-hc` 产生到 `scanme.sh:80/53` 的 TCP/UDP IPv4/IPv6 外联，属于本机健康检查流量；出站审计可据此识别。
- `-passive` 产生到 Shodan InternetDB 的 HTTPS 请求，目标侧没有对应流量；第三方 API 日志会记录查询 IP，存在资产信息外泄面。
- `-rev-ptr` 产生 DNS PTR 查询（可能走系统 resolver），随后普通扫描仍会在目标侧留下 SYN/连接。
- `-pd` 会向 ProjectDiscovery Cloud 上传结果；`-mp` 在本机开 metrics 端口；两者都可作为外发/本地暴露审计点。
- 本机输出文件与 `-pd` 上传内容可能含 IP/端口/主机名，按敏感材料保护。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在本机运行 naabu，未查询 Shodan/PDCP 或扫描目标。
- naabu v2.8.0（tag `v2.8.0`，提交 `aab9daa290b5ffe992206c8ad0c9b99ffa5487bf`，MIT）：`pkg/runner/options.go` 的 `-passive/-rev-ptr/-hc/-resume/-stream/-mp/-auth/-pd/-dashboard/-duc` 定义与默认值；`pkg/runner/validate.go` 的 passive 自动 stream、stream 禁用 resume/nmap/stats；`pkg/runner/runner.go` 的 InternetDB 请求、`-verify` 主动验证与 stream 分支；`pkg/runner/healthcheck.go` 的 `scanme.sh` 外联；`cmd/naabu/main.go` 的 PDCP 上传初始化；`pkg/runner/targets.go` 的 `-rev-ptr`。
- 仅引用命令语法与行为，未复制源码；取得 2027-01-02 UTC；仅限书面授权的目标与网络环境。
