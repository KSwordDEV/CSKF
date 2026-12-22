# SNMP 批量枚举（R-SCN-19）

- 服务：SNMP（v1/v2c 社区名猜测与 MIB 树枚举） ｜ 端口：161/udp ｜ 动作：批量猜测 community 并枚举 system、接口、ARP、主机等 MIB 子树 ｜ 工具：`onesixtyone`、`snmpwalk`、`snmpget` ｜ 适用系统与版本：net-snmp 5.9.x（核对 5.9.5.x）与 onesixtyone（Kali Rolling）；被测设备为 net-snmp Agent 或常见网络设备的 SNMP 实现 ｜ 前提：161/UDP 可达；无 MIB 或缺 community 字典时仍可用数字 OID 工作 ｜ 占位符：`<TARGET_IP>`、`<COMMUNITY>`、`<COMMUNITIES>` ｜ 证据状态：靶场实测

## 社区名批量猜测

`onesixtyone -c <COMMUNITIES> <TARGET_IP>`
条件：161/UDP 可达但不掌握 community 字符串时使用；字典每行一个 community。
作用：-c 指定字典，onesixtyone 并发发送探测，命中行依次显示目标 IP、方括号中的 community 与 sysDescr，可直接整理进结果表。

## OID 定位与 MIB 缺失

`snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1`
条件：已知可用 community，需要拉取 system 子树（sysDescr、sysObjectID、sysName、sysLocation 等）时使用。
作用：-v2c 选 SNMPv2c，-c 给 community；以数字 OID 结尾可绕开本地 MIB 缺失，输出各 OID 的名称与值。
`snmpget -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1.5.0`
条件：只需要 system 组的单个标量（如 sysName 的 `.1.1.5.0`）时使用。
作用：snmpget 只取一个 OID 的值；成功输出 `SNMPv2-MIB::sysName.0 = STRING: <值>`，对象不存在时输出 `No Such Object`。
`snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.2.2.1.2`
条件：需要列出网络接口名（ifDescr 列）时使用。
作用：遍历 `ifDescr` 列，输出每个接口的索引与名称。
`snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 system`
条件：仅用于验证本地 MIB 是否加载；无 MIB 时会失败，应改用数字 OID。
作用：以符号名 `system` 遍历同一子树；本地未加载 MIB 时报 `Unknown Object Identifier`，与目标无关。

## 预期输出与失败分支

- 数字 OID 成功：sysDescr 字符串、sysObjectID（如 `iso.3.6.1.4.1.8072.3.2.10`，8072 为 net-snmp 企业号）、sysName、sysLocation、sysServices，以及接口名列表（如 `lo`）。
- 符号名失败：`system: Unknown Object Identifier (Sub-id not found: (top) -> system)`；属客户端 MIB 未加载，不是服务端问题。可安装 `snmp-mibs-downloader` 后加 `-m ALL`，或直接用数字 OID。
- 错误 community：超时后打印 `Timeout: No Response from <TARGET_IP>`，退出码仍为 0，不要用退出码判定失败。
- `Timeout` 的其它原因：community 错误、服务仅允许特定来源或 ACL 限制；换社区字典、复核 `-v2c`/`-v3`。
- community 命中但只有 system 组：继续枚举 `1.3.6.1.2.1.2`（接口）、`1.3.6.1.2.1.4.20`（ARP）、`1.3.6.1.2.1.25`（主机资源，设备支持时）。
- 无命中：记录为「161 不可达或 community 未知」，换方向。

## 对应检测观测

- onesixtyone 的固定流量模式：对单主机连续发多个不同 community，默认 10ms 间隔。
- 成功 community 后的 GETNEXT/GETBULK 遍历，覆盖完整子树。
- 若 community 仅允许管理网，来自非管理网的请求在设备侧不可见——需边界防火墙日志配合。

## 来源与许可

- 项目自行补写，MIT 许可；onesixtyone、net-snmp 5.9.5.x 在 Kali Rolling 靶场实测。
- 工具许可按各自上游仓库。
