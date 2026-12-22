# Suricata 运行与规则加载（R-PROTO-12）

- 服务：Suricata IDS ｜ 端口：—（`-i <IFACE>` 实时抓包） ｜ 动作：配置与规则自检、离线读 pcap、实时抓包并加载规则 ｜ 工具：`suricata` ｜ 适用系统与版本：Linux，Suricata 7.x–8.x ｜ 前提：`-r` 读 pcap 不需 root，实时抓包与绑定控制 socket 需 root；回环 pcap 的 TCP 校验和常为错，需 `-k none` ｜ 占位符：`<PCAP>`、`<RULES>`、`<OUTDIR>`、`<IFACE>`、`<HOME_NET>` ｜ 证据状态：靶场实测

## 版本与配置自检

`suricata --version`
条件：确认安装版本与 libhtp 版本时使用。
作用：打印 `Suricata x.y.z rev ...` 与 libhtp 版本，规则与配置语法支持以它为准。
`suricata -T -c /etc/suricata/suricata.yaml -S /etc/suricata/rules/<RULES>`
条件：修改配置或规则后、正式运行前做语法自检时使用。
作用：`-T` 只加载配置与规则并校验后退出，`-c` 指定配置，`-S` 指定规则文件；成功输出 `Configuration provided was successfully loaded. Exiting.`，`rc=0`。

## 离线读 pcap

`sudo suricata -r <PCAP> -k none -c /etc/suricata/suricata.yaml -S <RULES> -l <OUTDIR>`
条件：以 root 分析 pcap 并输出日志目录时使用。
作用：`-r` 读 pcap，`-k none` 跳过校验和检查，`-c` 指定配置，`-S` 只加载指定规则文件，`-l` 指定输出目录。
`suricata -r <PCAP> -k none -c /etc/suricata/suricata.yaml -S <RULES> -l <OUTDIR>`
条件：以普通用户读 pcap 时使用；无法绑定 unix socket 会有权限警告，不影响分析。
作用：参数同上，不加 sudo；`<OUTDIR>` 需对当前用户可写。

判读：运行结束后 `<OUTDIR>` 下生成 `eve.json`、`fast.log`、`stats.log`、`suricata.log`。

## 运行模式与常用选项

`suricata -r <PCAP> -k none --runmode single -c /etc/suricata/suricata.yaml -S <RULES> -l <OUTDIR>`
条件：需要显式指定离线单线程模式时使用（离线读 pcap 默认即此模式）。
作用：`--runmode single` 单线程跑完即退出。
`sudo suricata -i <IFACE> -D -c /etc/suricata/suricata.yaml -l <OUTDIR>`
条件：实时抓包并以守护进程运行时使用，需 root。
作用：`-i` 指定接口，`-D` 后台守护，`-l` 指定日志目录。
`suricata -r <PCAP> -k none --set vars.address-groups.HOME_NET=<HOME_NET> -S <RULES> -l <OUTDIR>`
条件：规则依赖 `$HOME_NET` 且不想改 yaml 时使用。
作用：`--set` 以点号路径覆盖配置键，`vars.address-groups.HOME_NET` 即规则中的 `$HOME_NET` 网段（如 `10.0.0.0/8`）。

判读：不设 `HOME_NET` 时 `$HOME_NET` 相关规则不会命中；覆盖后这些规则开始产生告警。规则是否生效看 `suricata.log` 中的 `Loading ... signatures` 行与 `eve.json` 里的 `alert.signature`。

## 常见失败输出与下一分支

- `E: detect-parse: unknown rule keyword 'tcp.dport'` → 该关键字不合法；Suricata 规则里写 `tcp.dp` 或 `flow:to_server`，不要用 Wireshark 字段名。
- `W: pcap: ... packets have an invalid checksum` → 加 `-k none`（回环 tcpdump 校验和不修正）。
- `E: detect-parse: no terminating ";" found` + `E: suricata: Loading signatures failed.` → 规则行缺少结尾分号或引号未闭合，按行修复后重新 `-T`。
- `W: detect: No rule files match the pattern ...suricata.rules` → 未配置规则或路径不存在；用 `-S` 指定自己的规则文件。
- `Unix socket bind(/var/run/suricata/suricata-command.socket) error: Permission denied` → 非 root 运行时的已知警告，不影响 pcap 分析，可忽略或用 root。
- Hyperscan 缓存写入警告（`Unable to write ...hyperscan cache`）→ 非 root 权限问题，不影响检测。

## 对应检测观测

- `stats.log` 的 `detect.alert` 是本次匹配告警数；`app_layer.flow.*` 是各协议会话数，可用于确认解码器是否认出了流量（见 [SuricataEVE.md](SuricataEVE.md)）。
- 规则未命中 `$HOME_NET` 相关条件时应先确认网表变量（需要 `--set` 或改 yaml 里的 `vars.address-groups`）。

## 来源与许可

- 命令来自 Suricata 8.x 实测与官方文档；Suricata 为 GPL-2.0；卡片为项目补写，MIT 许可。
