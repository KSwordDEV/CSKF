# Zeek 独立运行（R-PROTO-09）

- 服务：Zeek 网络分析 ｜ 端口：— ｜ 动作：检查版本与脚本路径、离线读 pcap、实时抓包并加载策略脚本 ｜ 工具：`zeek`、`zeek-config`、`zeek-cut`、`ip` ｜ 适用系统与版本：Linux，Zeek 5.x（5.1.x） ｜ 前提：已安装 Zeek（apt 版可能与系统 `libc6` 版本要求冲突，可改用容器镜像 `zeek/zeek` 或源码/二进制包）；实时抓包需 root 或 `CAP_NET_RAW` ｜ 占位符：`<IFACE>`、`<PCAP>`、`<LOGDIR>` ｜ 证据状态：文档核对

## 启动前检查与版本

`zeek --version`
条件：确认 Zeek 是否已安装及版本时使用。
作用：打印版本；输出 `zeek: command not found` 即未安装。
`zeek-config --zeekpath`
条件：需要定位内置脚本目录时使用。
作用：输出内置脚本搜索路径（通常 `/opt/zeek/share/zeek` 或 `/usr/share/zeek`）。
`ip -br link`
条件：抓包前检查网卡状态时使用。
作用：`-br` 简洁输出接口名、状态与地址；实时抓包还要求网卡处于混杂模式且驱动支持 `AF_PACKET`。

## 离线读 pcap 并输出日志

`zeek -C -r <PCAP> -e 'exit(0)'`
条件：用默认脚本集离线读 pcap 并处理完即退出时使用。
作用：`-r` 读 pcap，`-C` 跳过校验和检查（回环抓包校验和是错的，必须加），`-e 'exit(0)'` 处理完退出；不带 `-e` 时会保持运行等待新包。
`zeek -C -r <PCAP> local`
条件：需要加载 `local.zeek`（站点脚本入口）时使用。
作用：把脚本名 `local` 作为参数加载，按 `local.zeek` 中的 `@load` 决定策略。

判读：产物默认写到当前目录，每次运行覆盖同名日志（不是追加）。实际文件名（Zeek 5.x）：`conn.log`、`http.log`、`dns.log`、`ssl.log`、`smb_files.log`、`ssh.log`、`weird.log`、`files.log`、`notice.log`。默认以 TSV 输出，带 `#separator`、`#fields`、`#types` 等 `#` 头行。

`zeek-cut id.orig_h id.resp_h id.resp_p method uri < http.log | head`
条件：需要从 http.log 按字段名取列时使用。
作用：`zeek-cut` 读 stdin 的 TSV 并按 `#fields` 字段名输出指定列，`head` 只看前几行。
`zeek-cut query qtype_name answers < dns.log | head`
条件：需要查看 DNS 查询名、类型与应答时使用。
作用：按字段名取 `query`、`qtype_name`、`answers` 三列。
`zeek-cut ts uid proto orig_bytes resp_bytes < conn.log | head`
条件：需要查看连接时间、uid、协议与字节数时使用。
作用：按字段名取对应列，便于快速抽查 conn.log。

## 实时抓包

`sudo zeek -i <IFACE> local`
条件：实时抓取某接口流量时使用，需要 root 或 `CAP_NET_RAW`。
作用：`-i` 指定接口，日志同样写到当前目录。
`sudo zeek -i <IFACE> local -e 'redef Log::default_logdir = "<LOGDIR>";'`
条件：需要把实时抓包的日志写到指定目录时使用。
作用：`-e` 执行一段脚本，`redef Log::default_logdir` 把日志目录改到 `<LOGDIR>`；不要在此加 `exit(0)`，否则会立即退出。

## 加载额外的策略脚本

`zeek -C -r <PCAP> /usr/share/zeek/policy/protocols/conn/conn-scan.zeek local`
条件：需要启用扫描检测等额外策略时使用。
作用：脚本按参数顺序加载，`conn-scan.zeek` 做端口扫描检测并把命中写入 `notice.log`，`local` 加载站点默认策略。
`zeek -C -r <PCAP> local`
条件：只需要站点默认脚本集时使用。
作用：`local.zeek` 中可含 `@load` 语句组合多个策略。

判读：`weird.log` 记录协议异常（如长度不符、数据未消费），扫描检测会写入 `notice.log`；`conn.log` 的 `conn_state`（SF 正常关闭、S0 无应答、REJ 被拒）是判断扫描/连接失败的核心列。

## 预期输出与失败分支

- `zeek: command not found` → 未安装；apt 有候选但可能与系统 `libc6` 版本要求冲突装不上，改用容器镜像或源码/二进制包。
- 运行时报 `bad module ...` 或 `not a zeek file` → 脚本路径不对，用 `zeek-config --zeekpath` 找内置脚本目录。
- 日志为空 → 驱动丢包或网卡不在混杂模式；先 `ip -br link`，`sudo ip link set <IFACE> promisc on`。
- 需要输出 JSON：`-e 'redef LogAscii::use_json=T;'` 或 `zeek -C -r <PCAP> LogAscii::use_json=T`。

## 对应检测观测

- `conn.log` 的 `conn_state`、`history` 组合（`S0`、`Sr`）是端口扫描与未授权建连的通用判据。
- `dns.log` 的 `query` 长度分布、`answers` 为空比例可做 DNS 隧道/TXT 滥用检测的基线；`ssl.log` 的 `server_name`、`ja3` 对应 SNI 与客户端指纹。
- 与 Suricata 的 `eve.json` 可按下划线 `uid` 关联（Suricata 会读取 zeek 日志里的 flows 做关联）。

## 来源与许可

- 命令来自 Zeek 5.x 文档（`zeek -r`、`zeek-cut`、`policy/protocols/conn/conn-scan.zeek`）；Zeek 为 BSD-3-Clause；卡片为项目补写，MIT 许可。
