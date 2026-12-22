# Zeek 独立运行（R-PROTO-09）

- 适用系统与版本：Zeek 5.1.1（Kali apt 仓库候选 5.1.1-0kali3，ZKG/官方文档）。
- 前提：本机（Kali Roll 2026.3，glibc 2.43）**装不上** apt 版 Zeek：`libc6 (< 2.38)` 依赖冲突。可用 docker 镜像 `zeek/zeek`，或从源码/二进制包安装。下列命令按官方 5.x 文档核对，标记「文档核对」而非实测。
- 占位符：`<IFACE>`、`<PCAP>`、`<LOGDIR>`。
- 证据状态：文档核对（本机未安装，`work/redteam/lab-20261226/raw/run7.txt:120-127` 记录了 `zeek: command not found` 与依赖冲突）。

## 启动前检查与版本

```bash
# 确认是否可执行与版本
zeek --version
# 查看内置脚本目录（通常 /opt/zeek/share/zeek 或 /usr/share/zeek）
zeek-config --zeekpath
# 检查 NIC 是否处于混杂模式、驱动是否支持 AF_PACKET
ip -br link
```

## 离线读 pcap 并输出日志

```bash
# -r 读 pcap，-C 跳过校验和检查（回环抓包校验和是错的，必须加）
# -e 结束即退出，不带 -e 时会保持运行等待新包
zeek -C -r <PCAP> -e 'exit(0)'
# 更常见的写法：指定脚本所在目录
zeek -C -r <PCAP> local
```

产物默认写到当前目录，每次运行覆盖同名日志（不是追加）。实际文件名（Zeek 5.x）：`conn.log`、`http.log`、`dns.log`、`ssl.log`、`smb_files.log`、`ssh.log`、`weird.log`、`files.log`、`notice.log`。

- 默认以 TSV 输出，带 7 行 `#` 头（`#separator`、`#fields`、`#types`）。
- 用 `zeek-cut` 按字段名切列（随包安装）：

```bash
# zeek-cut 读取 stdin 的 TSV，按字段名取列
zeek-cut id.orig_h id.resp_h id.resp_p method uri < http.log | head
zeek-cut query qtype_name answers < dns.log | head
zeek-cut ts uid proto orig_bytes resp_bytes < conn.log | head
```

## 实时抓包

```bash
# 实时抓取某接口（需要 root 或 CAP_NET_RAW），日志同样写到当前目录
sudo zeek -i <IFACE> local
# 指定日志目录（-e 设置 Log::default_logdir）
sudo zeek -i <IFACE> local -e 'redef Log::default_logdir = "<LOGDIR>"; exit(0)'
```

## 加载额外的策略脚本

```bash
# 常用脚本：conn/dns/http 基础日志 + 扫描检测 + 敏感路径告警
zeek -C -r <PCAP> /usr/share/zeek/policy/protocols/conn/conn-scan.zeek local
# 脚本路径与 local.zeek 组合；local.zeek 里可含 @load 语句
zeek -C -r <PCAP> local
```

判读：`weird.log` 记录协议异常（如长度不符、数据未消费），扫描检测会写入 `notice.log`；`conn.log` 的 `conn_state`（SF 正常关闭、S0 无应答、REJ 被拒）是判断扫描/连接失败的核心列。

## 失败输出与下一分支

- `zeek: command not found` → 未安装；apt 有候选但依赖冲突（实测 `libc6` 版本要求与系统 `2.43` 冲突，装不上），改用容器或源码。
- 运行时报 `bad module ...` 或 `not a zeek file` → 脚本路径不对，用 `zeek-config --zeekpath` 找内置脚本目录。
- 日志为空 → 驱动丢包或网卡不在混杂模式；先 `ip -br link`，`sudo ip link set <IFACE> promisc on`。
- 需要输出 JSON：`-e 'redef LogAscii::use_json=T;'` 或 `zeek -C -r x.pcap LogAscii::use_json=T`。

## 对应检测观测

- `conn.log` 的 `conn_state`、`history` 组合（`S0`、`Sr`）是端口扫描与未授权建连的通用判据。
- `dns.log` 的 `query` 长度分布、`answers` 为空比例可做 DNS 隧道/TXT 滥用检测的基线；`ssl.log` 的 `server_name`、`ja3` 对应 SNI 与客户端指纹。
- 与 Suricata 的 `eve.json` 可按下划线 `uid` 关联（Suricata 会读取 zeek 日志里的 flows 做关联）。

## 来源与许可

- 命令来自 Zeek 5.x 文档（`zeek -r`、`zeek-cut`、`policy/protocols/conn/conn-scan.zeek`）。
- Zeek 为 BSD-3-Clause；测试环境原始输出在 `work/redteam/lab-20261226/raw/run7.txt:120-127`。
