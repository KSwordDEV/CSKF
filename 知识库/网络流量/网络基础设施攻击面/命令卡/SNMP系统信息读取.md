# SNMP 系统信息读取（R-NET-01）

- 服务：SNMP（UDP）
- 端口：161/udp
- 动作：用社区串或 v3 用户读取系统子树与设备标识
- 工具：`snmpwalk`、`snmpget`、`snmpbulkwalk`
- 适用系统与版本：NET-SNMP 5.9.x；靶场实测 5.9.5.2
- 前提：目标 UDP 161 可达且已授权；需准备社区串或 v3 凭据
- 占位符：`<TARGET_IP>`、`<COMMUNITY>`、`<WRONG_COMMUNITY>`、`<RW_COMMUNITY>`、`<USER>`
- 证据状态：靶场实测

## 系统子树读取

```bash
snmpwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1
```
条件：已知 SNMPv2c 社区串，需要读取 system 子树的基本身份信息时使用。
作用：-v2c 指定 SNMPv2c，-c 指定社区串，最后的数字 OID 1.3.6.1.2.1.1 是 system 子树。

```bash
snmpget -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1.1.0 1.3.6.1.2.1.1.5.0
```
条件：只需要 sysDescr 与 sysName 两个标量值时使用。
作用：snmpget 一次读取给定 OID 列表，末尾 `.0` 表示该对象实例。

```bash
snmpbulkwalk -v2c -c <COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1
```
条件：需要更高效地一次取回整棵子树时使用（支持 GETBULK 的设备）。
作用：snmpbulkwalk 使用 SNMPv2 批量读取机制，参数同 snmpwalk。

## 失败分支探测

```bash
snmpwalk -v2c -c <WRONG_COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1
```
条件：验证设备是否不响应错误社区串时使用；结果用于区分服务未响应/社区串错误。
作用：-c 换成错误社区串，其余参数不变。

```bash
snmpwalk -v3 -u <USER> -l noAuthNoPriv <TARGET_IP>:161 1.3.6.1.2.1.1
```
条件：确认设备是否配置 SNMPv3 用户时使用；-l noAuthNoPriv 为无认证无加密级别。
作用：-v3 启用 SNMPv3，-u 指定用户名，-l 指定安全级别。

```bash
snmpget -v2c -c <RW_COMMUNITY> <TARGET_IP>:161 1.3.6.1.2.1.1.6.0
```
条件：需要判断读写社区串是否存在时使用；读出后不要进行写入变更。
作用：-c 使用读写社区串读取 sysLocation 标量。

## 预期输出与失败分支

- 成功：逐行 `iso.3.6.1.2.1.1.1.0 = STRING: "Linux <主机名> <内核版本> ..."`、`...1.5.0 = STRING: "<主机名>"`、`...1.6.0 = STRING: "<位置>"`、`...1.4.0 = STRING: "<联系人>"`。
- 符号名失败（MIB 未安装）：`sysDescr.0: Unknown Object Identifier (Sub-id not found: (top) -> sysDescr)`；改用数字 OID。
- 错误社区串：`Timeout: No Response from <TARGET_IP>:161`，`rc=1`。
- v3 用户不存在：`snmpwalk: Unknown user name`。
- 版本不匹配/访问列表限制：`Timeout`、`No Such Object` 或 `authorizationError`；检查目标 ACL 与版本。

## 对应检测观测

- 网络 IDS 的 SNMP 社区串爆破、UDP 161 扫描与 `system` 子树批量读取。
- 设备日志中的 SNMP 认证失败与系统组变更，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- 从不要的业务网段访问设备管理面，见 [横向移动机制检测映射](../../网络与内网移动/横向移动机制/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 NET-SNMP 5.9.5.2 靶场实测及 `snmpwalk --help`、`man snmpd.conf`。
