# SNMP 与时间（R-REC-08）

- 适用系统与版本：实测 snmpwalk/snmpget（net-snmp 5.9.5.2）、onesixtyone（Kali Rolling 2026.3，WSL2）。
- 前提：161/UDP 可达；需要正确的 community 字符串（v1/v2c）。本卡在本地授权靶场做。
- 占位符：`<TARGET_IP>`、`<COMMUNITY>`、`<COMMUNITIES>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run2.txt` 第 220–248 行）。

靶场：snmpd 监听 `127.0.0.1:161`（UDP），`rocommunity labro 127.0.0.1`，`sysName lab-snmp`，`sysDescr "Lab SNMP Agent on Kali WSL"`。

## 查询系统 OID 子树

```bash
# 用数字 OID 1.3.6.1.2.1.1 查 system 子树（1.3.6.1.2.1.1.* 即 MIB-II system 组）
snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1
# 也可以用人类可读名 system，但只有在加载 MIB 时有效
snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 system
# 读单个标量：.0 是实例号
snmpget -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1.5.0
# 接口名：ifDescr 列 (.2.2.1.2)
snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.2.2.1.2
```

实测输出（`run2.txt` 第 220–240 行）：

- `iso.3.6.1.2.1.1.1.0 STRING: "Lab SNMP Agent on Kali WSL"`（sysDescr）
- `.1.2.0 OID: iso.3.6.1.4.1.8072.3.2.10`（sysObjectID，8072 是 net-snmp 企业号）
- `.1.3.0 Timeticks: (19818)`（sysUpTime，单位为 0.01 秒）
- `.1.4.0 STRING`（sysContact，靶场写了一个 `@lab.invalid` 邮箱）
- `.1.5.0 STRING: "lab-snmp"`（sysName，`snmpget` 也返回这一行）
- `.1.6.0 STRING: "Lab Rack 1"`（sysLocation）
- `.1.7.0 INTEGER: 72`（sysServices）
- 接口名：`.2.2.1.2.1 = "lo"`、`.2.2.1.2.2 = "Microsoft Corporation Device 0003"`。

`snmpwalk ... system` 报 `system: Unknown Object Identifier (Sub-id not found: (top) -> system)`：Kali 默认未安装/未配置 MIB 目录（或需 `-m` 指定），不是服务端错误。用数字 OID 可绕开 MIB 依赖；想用名字则安装 `snmp-mibs-downloader` 并设置 `-m ALL`。

## 社区名猜测与错误社区

```bash
# onesixtyone 用字典并发探测 v2c community；每行一个社区名
onesixtyone -c <COMMUNITIES> <TARGET_IP>
# 直接用错误 community 的预期失败
snmpwalk -v2c -c wrong <TARGET_IP>:161 1.3.6.1.2.1.1
```

实测：

- `onesixtyone -c communities.txt 127.0.0.1` → `127.0.0.1 [labro] Lab SNMP Agent on Kali WSL`，命中后直接带出 sysDescr。
- 错误 community 的 `snmpwalk` 先挂起到超时，再打印 `Timeout: No Response from 127.0.0.1:161`；注意该命令退出码仍是 `rc=0`，不要用退出码判断是否成功，要看输出。
- 探测不到响应也可能是防火墙或 ACL 限制（靶场 `rocommunity` 行只允许 `127.0.0.1`），不一定是 community 错误。

## 时间信息

靶场只有 sysUpTime 与系统时间，没有跑 NTP 服务。若要查时钟偏差（Kerberos 等依赖时间差小于 5 分钟），用普通客户端查询 NTP（123/UDP）：

```bash
# 查询 NTP，看 offset/delay 与 Stratum；不改变本机时间
ntpdate -q <NTP_IP>
# 或 chronyc 追踪
chronyc -n tracking
```

本卡未在靶场运行这两条，仅给出命令；证据状态为文档核对。SNMP 的 sysUpTime 可用来粗估在线时长：`Timeticks / 100 / 86400` 天。

## 失败输出与下一分支

- `Timeout: No Response`：先确认 `-v2c` 与 community；再试 `-v3` 或检查 UDP 161/出方向 ACL。
- `Unknown Object Identifier`：MIB 未加载，换数字 OID。
- community 命中：查 `1.3.6.1.2.1.2.2`（接口）、`1.3.6.1.2.1.4.20`（ARP）、`1.3.6.1.2.1.25`（主机资源，若支持），逐项读并保存。
- 无任何 community 命中：记录为「161 未开放或受 ACL 限制」，换赛道。

## 对应检测观测

- UDP 161 上来自单一来源的连续不同 community 请求（onesixtyone 的固定请求模式，默认 10ms 间隔）。
- SNMP walk 产生的连续 GETBULK/GETNEXT 序列，覆盖整棵 system/interfaces 子树。
- 允许 `rocommunity` 只绑定特定管理网时，越界来源会因无响应而不可见——这是盲区，需要边界防火墙记录。

## 来源与许可

- net-snmp 5.9.5.2、onesixtyone 在 Kali Rolling 2026.3 实测；工具许可按各自上游仓库。
- 靶场配置与输出在 `work/redteam/lab-20261222/`（本地，被 `.gitignore` 忽略）。
