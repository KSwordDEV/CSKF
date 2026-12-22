# Suricata 运行与规则加载（R-PROTO-12）

- 适用系统与版本：Linux；实测 Suricata 8.0.8（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：`-r` 读 pcap 不需要 root；实时抓包需 root。回环 pcap 里 TCP 校验和往往是错的，必须 `-k none`，否则 Suricata 会把包记为无效。
- 占位符：`<PCAP>`、`<RULES>`、`<OUTDIR>`、`<IFACE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run4.txt` 第 1–17 行、第 150–179 行）。

## 版本与配置自检

```bash
# 版本
suricata --version
# -T 只加载配置并检查规则语法，-c 指定配置，-S 指定规则文件；成功输出 Configuration provided was successfully loaded. Exiting.
suricata -T -c /etc/suricata/suricata.yaml -S /etc/suricata/rules/<RULES>
```

实测版本（`run4.txt:1-2`）：`Suricata 8.0.8 rev 1.0.0`，`libhtp 0.5.52`（视安装而定，以 `--version` 为准）。
实测 `-T`（`run4.txt:3-5`）成功输出 `Configuration provided was successfully loaded. Exiting.`。

## 离线读 pcap

```bash
# -r 读 pcap；-k none 跳过校验和检查；-l 指定输出目录；-S 只加载指定规则文件
sudo suricata -r <PCAP> -k none -c /etc/suricata/suricata.yaml -S <RULES> -l <OUTDIR>
# 本机以普通用户读 pcap 也可运行（但无法绑定 unix socket，会有权限警告）
suricata -r <PCAP> -k none -c /etc/suricata/suricata.yaml -S <RULES> -l <OUTDIR>
```

实测（`run4.txt:6-11`）：读 252 包 pcap，耗时约 0.x 秒，输出目录生成：`eve.json`、`fast.log`、`stats.log`、`suricata.log`。

## 运行模式与常用选项

```bash
# --runmode single 表示单线程跑完即退出（离线读 pcap 默认就是这个）
suricata -r <PCAP> -k none --runmode single -c /etc/suricata/suricata.yaml -S <RULES> -l <OUTDIR>
# 实时抓包（root）：-i 指定接口，-D 后台守护；-l 指定日志目录
sudo suricata -i <IFACE> -D -c /etc/suricata/suricata.yaml -l <OUTDIR>
# 覆盖 HOME_NET 等变量（无需改 yaml）
suricata -r <PCAP> -k none --set vars.address-groups.HOME_NET=127.0.0.0/8 -S <RULES> -l <OUTDIR>
```

实测 `--set vars.address-groups.HOME_NET=127.0.0.0/8` 后，规则里 `$HOME_NET` 相关告警从 0 变成 9 条（7 DNS + 1 admin + 1 api + 1 SSH 方向的告警，`run4.txt:157-166`）。

判读规则是否生效，看 `suricata.log` 中的 `Loading ... signatures` 行与 `eve.json` 里的 `alert.signature`。

## 常见失败输出与下一分支

- `E: detect-parse: unknown rule keyword 'tcp.dport'` → 该关键字不合法；Suricata 规则里写 `tcp.dp` 或 `flow:to_server`，不要用 Wireshark 字段名。
- `W: pcap: 1/1th of packets have an invalid checksum` → 加 `-k none`（回环 tcpdump 校验和不修正）。
- `E: detect-parse: no terminating ";" found` + `E: suricata: Loading signatures failed.` → 规则行缺少结尾分号或引号未闭合，按行修复后重新 `-T`。
- `W: detect: No rule files match the pattern /var/lib/suricata/rules/suricata.rules` → 未配置规则或路径不存在；用 `-S` 指定自己的规则文件。
- `Unix socket bind(/var/run/suricata/suricata-command.socket) error: Permission denied` → 非 root 运行时的已知警告，不影响 pcap 分析，可忽略或用 root。
- Hyperscan 缓存写入警告（`Unable to write ...hyperscan cache`）→ 非 root 权限问题，不影响检测。

## 对应检测观测

- `stats.log` 的 `detect.alert` 是本次匹配告警数；`app_layer.flow.*` 是各协议会话数，可用于确认解码器是否认出了流量（见 [SuricataEVE.md](SuricataEVE.md)）。
- 规则不试用 `$HOME_NET` 时应先确认网表变量（需要 `--set` 或改 yaml 里的 `vars.address-groups`）。

## 来源与许可

- 命令来自 Suricata 8.0.8 实测与官方文档；Suricata 为 GPL-2.0。
- 靶场配置与规则在 `work/redteam/lab-20261226/local.rules`，原始输出在 `raw/run4.txt`（本地）。
