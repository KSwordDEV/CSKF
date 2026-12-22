# SNMP 与时间（R-REC-08）

- 服务：SNMP（v1/v2c/v3）与 NTP 时间源 ｜ 端口：161/udp、123/udp ｜ 动作：查询 system 子树、猜测 community、核对时间偏差 ｜ 工具：`snmpwalk`、`snmpget`、`onesixtyone`、`ntpdate`、`chronyc` ｜ 适用系统与版本：net-snmp 5.9.x、onesixtyone（Kali Rolling 验证）；ntpdate/chronyc 仅文档核对 ｜ 前提：161/UDP 可达且 community 正确（v1/v2c）；仅在授权范围内做 ｜ 占位符：`<TARGET_IP>`、`<COMMUNITY>`、`<COMMUNITIES>` ｜ 证据状态：靶场实测

## 查询系统 OID 子树

`snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：需要遍历 MIB-II system 组（`1.3.6.1.2.1.1.*`）时使用。
作用：`-v2c` 用 v2c、`-c` 指定 community，`<TARGET_IP>:161` 可写端口，末尾数字 OID 不依赖 MIB 文件。
`snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 system`
条件：本机已加载 MIB、希望用可读名 `system` 查询时使用。
作用：语义同数字 OID；未配置 MIB 目录时报 `Unknown Object Identifier`，不是服务端错误。
`snmpget -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1.5.0`
条件：只需要读单个标量（如 sysName）时使用。
作用：末尾 `.0` 是实例号，只返回该实例的值而不用遍历整棵子树。
`snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.2.2.1.2`
条件：需要列出接口名（ifDescr 列）时使用。
作用：遍历 `.2.2.1.2` 列，返回每个接口索引对应的名称。

判读：system 组常见字段：`sysDescr`（设备/Agent 描述）、`sysObjectID`（厂商企业号，如 `iso.3.6.1.4.1.8072.3.2.10` 中 8072 为 net-snmp）、`sysUpTime`（`Timeticks`，单位 0.01 秒）、`sysContact`、`sysName`、`sysLocation`、`sysServices`。接口名示例：`.2.2.1.2.1 = "lo"`，其后索引依次为各网卡的描述串。`snmpwalk ... system` 报 `system: Unknown Object Identifier (Sub-id not found: (top) -> system)` 说明本机未安装/未配置 MIB（或需 `-m` 指定），用数字 OID 绕开；想用名字则安装 `snmp-mibs-downloader` 并设置 `-m ALL`。

## 社区名猜测与错误社区

`onesixtyone -c <COMMUNITIES> <TARGET_IP>`
条件：需要用字典并发探测 v2c community 时使用。
作用：`-c` 指定字典（每行一个社区名），命中后一行直接带出 sysDescr。
`snmpwalk -v2c -c wrong <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：用错误 community 观察预期失败回显时使用。
作用：请求会在超时后返回 `Timeout: No Response from <TARGET_IP>:161`。

判读：`onesixtyone` 命中时每行先给出 `<TARGET_IP>`，方括号内为命中的 `<COMMUNITY>`，其后直接带出该 Agent 的 sysDescr 文本。错误 community 的 `snmpwalk` 先挂起到超时再打印 `Timeout: No Response`，注意退出码仍是 `rc=0`，不要用退出码判断是否成功，要看输出。探测不到响应也可能是防火墙或 ACL 限制（`rocommunity` 只允许特定来源），不一定是 community 错误。

## 时间信息

靶场仅有 sysUpTime 与系统时间、未运行 NTP 服务时，只能用 sysUpTime 粗估在线时长：`Timeticks / 100 / 86400` 天。若要查时钟偏差（Kerberos 等依赖时间差小于 5 分钟），用普通客户端查询 NTP（123/UDP）；以下两条为文档核对，未在靶场运行：

`ntpdate -q <TARGET_IP>`
条件：需要查询目标 NTP 的偏差且不改变本机时间时使用（仅文档核对）。
作用：`-q` 只查询不设置时间，输出 offset/delay 与 Stratum。
`chronyc -n tracking`
条件：本机以 chrony 同步、需查看当前同步源与系统时钟偏移时使用（仅文档核对）。
作用：`-n` 不解析主机名，输出参考源、Stratum 与偏移量。

## 预期输出与失败分支

- `Timeout: No Response`：先确认 `-v2c` 与 community；再试 `-v3` 或检查 UDP 161/出方向 ACL。
- `Unknown Object Identifier`：MIB 未加载，换数字 OID。
- community 命中：查 `1.3.6.1.2.1.2.2`（接口）、`1.3.6.1.2.1.4.20`（ARP）、`1.3.6.1.2.1.25`（主机资源，若支持），逐项读并保存。
- 无任何 community 命中：记录为「161 未开放或受 ACL 限制」，换赛道。

## 对应检测观测

- UDP 161 上来自单一来源的连续不同 community 请求（onesixtyone 的固定请求模式，默认 10ms 间隔）。
- SNMP walk 产生的连续 GETBULK/GETNEXT 序列，覆盖整棵 system/interfaces 子树。
- `rocommunity` 只绑定特定管理网时，越界来源会因无响应而不可见——这是盲区，需要边界防火墙记录。

## 来源与许可

- net-snmp 5.9.x、onesixtyone 在 Kali Rolling 2026.x 实测；工具许可按各自上游仓库；项目补写部分许可 MIT。
