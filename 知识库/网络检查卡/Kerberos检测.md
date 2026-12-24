# Kerberos 网络检测（B-NET-05）

适用系统与版本：Windows Server 2016/2019/2022 域控与成员机、支持 Kerberos 解码的 Zeek 5.x+ ｜ 权限与前提：读取域控安全日志需管理员或 `Event Log Readers` 组；读取 `kerberos.log` 需采集端只读访问权限；时间窗与基线需同域内对照 ｜ 完整命令：`wevtutil qe Security /q:"*[System[(EventID=4768 or EventID=4769)]]"`，Zeek 解析 `kerberos.log` ｜ 预期输出或字段样例：事件 ID、`TargetUserName`、`ServiceName`、`TicketEncryptionType`、`TicketOptions`、`IpAddress`；Zeek 字段 `id.orig_h`、`request_type`、`cipher`、`success` ｜ 失败或空结果判据：查询无输出需核对审计策略是否开启、日志是否轮转、时区；单条 4769 不等于攻击，需看频次、加密类型与 SPN 分布 ｜ 对应事件与日志字段：Windows Security 4768（TGT 请求）、4769（TGS 请求）、4771（预认证失败）、4776（NTLM 凭据校验）、4740（账户锁定）；KDC 日志 `%SystemRoot%\System32\winevt\Logs\Security.evtx`；Zeek `kerberos.log`/`conn.log` ｜ 来源与许可：Microsoft Learn 安全审计事件文档、Zeek 官方脚本文档、MITRE ATT&CK T1558；文档核对 ｜ 证据状态：文档核对

## 适用系统与版本

- Windows 域控（Server 2016/2019/2022）安全日志可记录 4768/4769/4771/4778/4779；Kerberos 加密类型在事件中显示为十六进制（如 `0x12` AES-256、`0x17` RC4-HMAC）。
- Zeek 5.x 以上自带 `policy/protocols/kerberos/detect-kerberoasting.zeek` 等脚本能力（脚本名随发行版略有差异，先用 `zeek -NN | grep -i krb` 核对），`kerberos.log` 提供 `cipher`、`request_type`、`client`、`service` 字段。
- Linux 采集端需安装 `zeek` 或 `tshark`；`tshark` 可直接解码 Kerberos AS-REQ/TGS-REQ。

## 权限与前提

- 域控读取安全日志：本地 Administrators 或 `Event Log Readers`；只读查询不修改审计策略。
- 流量侧需在域控/核心交换镜像口或采集探针上取流量；Kerberos 默认 88/tcp、88/udp，均为明文外层但有握手与密文票据。
- 判断高频或降级必须基于同域、同时间窗、同用户基线；不要把合法应用服务大量请求 SPN 直接判为攻击。

## 完整命令

### 1. 域控安全日志：查询 4768/4769 并统计

```powershell
# 查询最近 24 小时 4768（TGT 请求）与 4769（TGS 请求），只读；时间窗按需调整
$since = (Get-Date).AddHours(-24)
$ev = Get-WinEvent -FilterHashtable @{
  LogName='Security'; Id=4768,4769,4771,4770; StartTime=$since
} -ErrorAction Stop

# 按事件 ID + 账户 + 客户端 IP 统计频次，升序排列观察异常高频
$ev | Group-Object Id, @{n='User';e={$_.Properties[0].Value}},
            @{n='Client';e={$_.Properties[6].Value}} |
  Sort-Object Count -Descending | Select-Object -First 30 Count, Name

# 拆解 4769 关键字段：ServiceName、加密类型、TicketOptions
$ev | Where-Object Id -eq 4769 | ForEach-Object {
  [pscustomobject]@{
    Time        = $_.TimeCreated
    User        = $_.Properties[0].Value
    Service     = $_.Properties[2].Value
    ClientIP    = $_.Properties[6].Value
    EncType     = '0x{0:X}' -f $_.Properties[8].Value
    TicketOpt   = '0x{0:X}' -f $_.Properties[7].Value
    Status      = $_.Properties[9].Value
  }
} | Export-Csv -NoTypeInformation -Encoding UTF8 .\kerberos_4769.csv

# 等价 wevtutil 只读查询（适合离线 evtx 导出前核对）
wevtutil qe Security /q:"*[System[(EventID=4769 and TimeCreated[timediff(@SystemTime) <= 86400000])]]" /f:text /c:50
```

参数说明：`Get-WinEvent -FilterHashtable` 按日志名、事件 ID、起始时间过滤；`Properties[n]` 为事件 XML 中 `Data` 的顺序索引（不同 Windows 版本若索引变化，以 `$_ | Format-List *` 与事件 XML `Get-WinEvent -ComputerName <DC> ...` 核对）；`wevtutil qe` 的 `/q` 为 XPath 过滤，`/c` 限制条数，`/f:text` 输出文本，只读不改日志。

### 2. 加密降级与 Kerberoasting 线索筛检

```powershell
# 线索 A：4769 中加密类型为 0x17（RC4-HMAC）的 TGS 请求；对照 AD 中启用 AES 的账户
$ev | Where-Object { $_.Id -eq 4769 -and $_.Properties[8].Value -eq 0x17 } |
  Group-Object @{n='User';e={$_.Properties[0].Value}},
               @{n='Service';e={$_.Properties[2].Value}} |
  Sort-Object Count -Descending | Select-Object -First 20 Count, Name

# 线索 B：短时间同一账户请求大量不同 ServiceName（SPN 枚举/批量票据请求特征）
$ev | Where-Object Id -eq 4769 | Group-Object @{n='User';e={$_.Properties[0].Value}} |
  ForEach-Object {
    $spns = $_.Group | ForEach-Object { $_.Properties[2].Value } | Sort-Object -Unique
    [pscustomobject]@{ User=$_.Name; TGS=$_.Count; UniqueSPN=$spns.Count }
  } | Sort-Object UniqueSPN -Descending | Select-Object -First 20

# 线索 C：4768 中 TicketOptions 为 0x2（AS-REQ 禁预认证？核对值）或预认证失败 4771 聚集
$ev | Where-Object Id -eq 4771 |
  Group-Object @{n='User';e={$_.Properties[0].Value}} |
  Sort-Object Count -Descending | Select-Object -First 20 Count, Name
```

判读：RC4 票据本身不必然恶意，需结合 `msDS-SupportedEncryptionTypes` 是否禁用 RC4、是否存在历史遗留应用；`4771` 大量失败配合单源 IP 可提示密码喷洒（后续核对 4625）。

### 3. 流量侧：Zeek `kerberos.log` 与 `tshark` 解码

```bash
# Zeek 采集后统计 AS-REQ/TGS-REQ 及加密类型分布（路径按实际日志目录替换）
awk -F'\t' 'NR>1 {print $2, $4, $10}' <ZEEK_LOG_DIR>/kerberos.log | sort | uniq -c | sort -nr | head -30
# 字段说明：$2 service 记录类型，$4 request_type（AS/TGS），$10 cipher；列号以本机 zeek-cut 输出表头核对
zeek-cut id.orig_h id.resp_h request_type success cipher error_msg < <ZEEK_LOG_DIR>/kerberos.log | head -20

# tshark 解码单个 pcap 中 Kerberos，提取请求类型与加密类型（合成 pcap 离线回放）
tshark -r <PCAP_PATH> -Y 'kerberos' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst \
  -e kerberos.msg_type -e kerberos.cipher -e kerberos.SNameString | head -40

# 按源 IP 统计 Kerberos TGS 请求数，识别单源高频
tshark -r <PCAP_PATH> -Y 'kerberos.msg_type == 13' -T fields -e ip.src | sort | uniq -c | sort -nr
```

说明：Zeek 默认不记录票据密文本体，只看元数据；`cipher` 值为 Kerberos 加密类型编号（十进制），与事件中的 `0x17`/`0x12` 对应关系需按枚举核对（如 23=0x17、18=0x12）。Suricata 侧可结合协议识别告警做兜底，主机事件仍是主证据。

## 预期输出或字段样例

PowerShell 汇总行（合成）：

```text
Count Name
----- ----
  142 4769, svc-sql, 192.0.2.15
   31 4768, alice, 192.0.2.20
```

4769 字段样例（合成）：

```text
Time                 User  Service        ClientIP     EncType TicketOpt Status
----                 ----  -------        --------     ------- --------- ------
2026-12-24 09:12:03  svc-sql  MSSQLSvc/db.contoso.example:1433  192.0.2.15  0x17  0x40810000  0x0
```

Zeek `kerberos.log`（合成字段值）：

```text
192.0.2.15  192.0.2.10  88  TGS  krbtgt  0.0.0.0  0x17  T  -
```

## 失败或空结果判据

- `Get-WinEvent` 报 `No events were found`：核对审计策略（`auditpol /get /category:*` 中的“账户登录/Kerberos 身份验证”）、日志轮转窗口和查询时间范围；空结果不能证明无攻击。
- `Access is denied`：当前账户不在 `Event Log Readers`/Administrators，改用授权只读账户或在 SIEM 中查询，不要提权绕过。
- 字段索引错位：不同系统版本 `Properties` 顺序可能不同，以事件 XML 标签为准；先 `Get-WinEvent -MaxEvents 1 | ForEach-Object { $_.ToXml() }` 核对。
- Zeek 无 `kerberos.log`：确认流量经过 88 端口且未做 NAT 破坏，检查 `loaded_scripts.log` 是否加载 Kerberos 解析；`tshark` 也无法解码时检查 pcap 是否为加密后的隧道流量。
- 只有单条 4769/0x17 不应直接定性：需结合 SPN 数量、账户权限和业务基线。

## 对应事件与日志字段

- Windows 安全日志路径：`%SystemRoot%\System32\winevt\Logs\Security.evtx`。
- 事件 ID：4768（Kerberos TGT 请求）、4769（TGS 请求）、4770（TGT 续期）、4771（预认证失败）、4776（NTLM 认证）、4740（账户锁定）；KDC 错误码与具体字段以目标 Windows Server 版本事件 XML 为准。
- 字段：`TargetUserName`、`TargetDomainName`、`ServiceName`、`TicketOptions`、`TicketEncryptionType`、`IpAddress`、`Status`、`FailureCode`。
- Zeek：`kerberos.log` 字段 `ts`、`id.orig_h`、`id.resp_h`、`request_type`、`success`、`cipher`、`client`、`service`、`error_msg`；`conn.log` 用于关联五元组。
- 关联机制见 [网络检测与协议日志检测映射](../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 来源与许可

- Microsoft Learn：安全审核事件文档（4768/4769/4771/4770/4740），https://learn.microsoft.com/windows/security/threat-protection/auditing/event-4769 ；版本：Windows Server 2016–2025 文档，取得时间 2026-12-24；许可：Microsoft 文档 Creative Commons Attribution 4.0（规范链接与署名）；适用条件：对应 Windows 事件日志 schema。
- Zeek 文档与脚本仓库，https://docs.zeek.org/ 与 https://github.com/zeek/zeek ；版本：5.x/6.x 文档，取得时间 2026-12-24；许可：BSD-3-Clause（Zeek 代码与脚本）；适用条件：Zeek 已加载 Kerberos 分析器。
- Wireshark/tshark 文档，https://www.wireshark.org/docs/ ；版本：4.x，取得时间 2026-12-24；许可：GPL-2.0-or-later；适用条件：`-Y` 显示过滤与 `-T fields`。
- MITRE ATT&CK：Steal or Forge Kerberos Tickets（T1558），https://attack.mitre.org/techniques/T1558/ ；取得时间 2026-12-24；许可：CC BY 4.0；适用条件：检测思路对照。
- 本卡命令与判据为项目整理（MIT），未在真实域控或生产流量上执行，示例输出为合成。
