# SMB/NetBIOS 检测规则（B-NET-04）

核对 Windows 管理共享访问（5140/5145）、命名管道与 SMB 版本/签名配置，并结合 Zeek `smb.log` 与 Suricata SMB 规则识别横向移动与未签名降级。只读采集与规则设计，不访问管理共享或执行横向命令。

适用系统与版本：Windows Server 2016+、Windows 10/11；Zeek 6.x–7.x、Suricata 8.0.2 ｜ 权限与前提：读取 Security 日志需管理员或 Event Log Readers；`Get-SmbServerConfiguration`/`Get-SmbConnection` 需管理员；网络侧需 445/tcp、139/tcp、137–138/udp 可见 ｜ 完整命令：`Get-WinEvent`、`Get-SmbServerConfiguration`、`Get-SmbClientConfiguration`、`Get-SmbConnection`、`Get-SmbShare`、`zeek-cut`、`suricata -T/-r` ｜ 预期输出或字段样例：5140/5145 `ShareName`、`ObjectName`、`IpAddress`、`AccessMask`；`RequireSecuritySignature`、`EnableSMB1Protocol`、`Dialect`、`Signed`；`smb.share`、`smb.named_pipe` ｜ 失败或空结果判据：5140/5145 为空先核对「Audit File Share」子类别；`smb.log` 无内容可能因为 SMB3 加密使内容不可解析 ｜ 对应事件与日志字段：5140、5142–5145、4624（登录类型 3）、7045、4688；Zeek `smb.log`、Suricata `event_type=smb`；`<LOG_PATH>`、`<RULE_PATH>`、`<EVENT_ID>` ｜ 来源与许可：Microsoft Learn、Zeek、Suricata 官方文档（2026-12-24 核对）＋项目自写规则 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Windows Server 2016+/Windows 10/11 的 SMB 服务器与客户端审计；`Get-SmbServerConfiguration` 等 cmdlet 属 `SmbShare` 模块。
- Zeek 6.x–7.x 的 `smb.log` 与 Suricata 8.0.2 的 SMB 解析及 `smb.share`、`smb.named_pipe` sticky buffer。
- 库内参考：[Suricata 8.0.2：EVE JSON 输出与字段格式](../参考资料/来源说明/Suricata%208.0.2：EVE%20JSON%20输出与字段格式.md)、[Zeek协议日志与日志框架](../参考资料/来源说明/Zeek协议日志与日志框架.md)、[tcpdump 与 libpcap 过滤表达式官方手册](../参考资料/来源说明/tcpdump%20与%20libpcap%20过滤表达式官方手册.md)。

## 权限与前提

- 只读查询：不创建/删除共享，不修改签名策略，不连接 `<SHARE>` 做写入测试。
- 占位符：`<TIME>`、`<SHARE>`、`<LOG_PATH>`、`<PCAP_PATH>`、`<OUT>`、`<RULE_PATH>`、`<TARGET_IP>`、`<EVENT_ID>`。
- 规则 SID 使用本地自定义段 9004xxx；上线前需与现有规则集去重。

## 完整命令

Windows 主机侧审计与配置核对：

```powershell
# 1) 高级审计策略：File Share 子类别决定 5140/5145 是否生成。
auditpol /get /category:"Object Access"

# 2) 管理共享与敏感共享访问（5140）及网络共享对象检查（5145）。
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=5140,5145; StartTime=<TIME>} |
    Where-Object { $_.Message -match '(C\$|ADMIN\$|IPC\$|<SHARE>)' } |
    Select-Object TimeCreated,Id,ProviderName,Message |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <LOG_PATH> 'smb_audit.csv')

# 3) 共享创建/修改/删除与网络登录类型 3、服务安装（7045）对照。
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624,5142,5143,5144; StartTime=<TIME>} |
    Where-Object { $_.Id -ne 4624 -or $_.Message -match 'Logon Type:\s*3' } |
    Select-Object TimeCreated,Id,Message
Get-WinEvent -FilterHashtable @{LogName='System'; Id=7045; StartTime=<TIME>} |
    Select-Object TimeCreated,Id,Message

# 4) 服务端 SMB 版本、签名与加密配置。
Get-SmbServerConfiguration |
    Select-Object EnableSMB1Protocol,EnableSMB2Protocol,RequireSecuritySignature,EnableSecuritySignature,EncryptData

# 5) 客户端签名要求、当前连接协商版本与签名状态。
Get-SmbClientConfiguration | Select-Object RequireSecuritySignature,EnableSecuritySignature
Get-SmbConnection | Select-Object ServerName,ShareName,Dialect,Encrypted,Signed
Get-SmbShare | Select-Object Name,Path,EncryptData
```

网络侧日志与 Suricata 规则样例：

```bash
# 6) Zeek smb.log 字段（列名与可用性按版本 #fields 核对）。
zeek-cut ts uid id.orig_h id.orig_p id.resp_h id.resp_p action share path service named_pipe < <LOG_PATH>/smb.log |
    grep -v '^#' | head -50

# 7) Suricata EVE JSON 提取 SMB 命名管道、共享名与用户。
jq -r 'select(.event_type=="smb") |
       [.timestamp,.src_ip,.dest_ip,.smb.command,.smb.share,.smb.named_pipe,.smb.filename,.smb.user] | @tsv' <LOG_PATH>/eve.json |
    head -50

# 8) tcpdump 快速确认 SMB/NetBIOS 流量是否可见（授权抓包或离线文件）。
tcpdump -nn -r <PCAP_PATH> 'port 445 or port 139 or port 137 or port 138' -c 100
```

```suricata
# 写入 <RULE_PATH>/smb_detection.rules；管理共享访问。
alert smb $HOME_NET any -> $HOME_NET 445 (msg:"SUSPICIOUS SMB ADMIN$ share access"; smb.share; content:"ADMIN$"; nocase; sid:9004001; rev:1;)
alert smb $HOME_NET any -> $HOME_NET 445 (msg:"SUSPICIOUS SMB C$ share access"; smb.share; content:"C$"; nocase; sid:9004002; rev:1;)

# 远程服务/横向工具常见命名管道（按实际工具清单扩充）。
alert smb $HOME_NET any -> $HOME_NET 445 (msg:"SUSPICIOUS SMB PSEXESVC named pipe"; smb.named_pipe; content:"PSEXESVC"; nocase; sid:9004003; rev:1;)
alert smb $HOME_NET any -> $HOME_NET 445 (msg:"SUSPICIOUS SMB remote lateral named pipe"; smb.named_pipe; content:"svcctl"; nocase; sid:9004004; rev:1;)
```

```bash
# 规则加载校验与离线复放。
suricata -T -S <RULE_PATH>/smb_detection.rules
suricata -r <PCAP_PATH> -l <OUT> -S <RULE_PATH>/smb_detection.rules
```

参数就地说明：`Get-WinEvent -FilterHashtable` 的 `Id=5140,5145` 与 `StartTime=<TIME>` 限定事件与时间窗；`auditpol /get /category:"Object Access"` 查看 `File Share` 与 `File System` 子类别；`Get-SmbConnection` 的 `Dialect` 显示协商版本（如 `3.1.1`、`2.1`、`1.5`），`Signed` 表示是否签名；`smb.share`/`smb.named_pipe` 是 Suricata SMB sticky buffer；`-T` 仅做规则加载测试。

## 预期输出或字段样例

```text
Subcategory                    Inclusion Setting
File Share                     Success and Failure
File System                    Success and Failure
```

```text
TimeCreated          Id    Message (节选)
<DATE>               5145  Network Share: \\<SERVER>\IPC$ ; Object Name: \PSEXESVC ; Access Mask: 0x12019f ; Ip Address: <SOURCE_IP>
<DATE>               5140  Share Name: \\<SERVER>\ADMIN$ ; User Name: <USER> ; Ip Address: <SOURCE_IP>
```

```text
EnableSMB1Protocol  EnableSMB2Protocol  RequireSecuritySignature  EncryptData
False               True                True                      False
```

```text
ServerName      ShareName   Dialect  Encrypted  Signed
<SERVER>        IPC$        3.1.1    False      True
```

判读要点：
- 管理共享（`ADMIN$`、`C$`、`D$`）与 `IPC$` 由非运维源 IP 或非运维账户访问，且伴随 5145 对 `PSEXESVC`、`svcctl`、`SCMR` 等命名管道的访问，以及 System 7045 服务安装，是典型横向移动线索。
- 5145 的 `Access Mask` 与 `Object Name` 用于区分读取、写入与管道打开；4624 登录类型 3 提供来源 IP 与账户，7045 提供服务二进制路径与启动账户。
- 基线判据：`RequireSecuritySignature=True`（服务端与客户端）、`EnableSMB1Protocol=False`、SMBv2/3 连接 `Signed=True`；出现 `Dialect=1.5`/`2.0.2` 或 `Signed=False` 需核对是否为旧系统或降级攻击。
- SMB3 加密会限制网络侧内容解析，此时主机侧 5140/5145 与 Sysmon/ETW 事件是主要证据来源。

## 失败或空结果判据

- `auditpol` 中 `File Share` 为 `No Auditing` → 5140/5145 不会生成；空结果不能写作「无管理共享访问」。
- `Get-WinEvent` 返回空但网络侧有 445 流量 → 审计未启用、时间窗过窄或访问目标为未开启审计的主机；先核对策略与 `<TIME>`。
- `Get-SmbServerConfiguration` 报 `Access is denied` → 需管理员会话；`SmbShare` 模块不可用时改用注册表/策略基线核对并注明版本差异。
- `zeek-cut` 报列不存在或 `smb.log` 为空 → Zeek 版本未生成该字段或 SMB3 加密导致仅能解析会话层；核对 `head -2 <LOG_PATH>/smb.log` 的 `#fields`。
- `jq` 输出中 `smb.named_pipe` 全为 `null` → Suricata 版本未启用对应 SMB 解析或 SMB 签名/加密导致明文管道名不可见；核对 Suricata 配置与版本。
- `suricata -T` 报 `unknown sticky buffer "smb.share"` / `"smb.named_pipe"` → 解析功能未开启或版本过低，按 `--build-info` 与规则文档调整。
- 5140/5145 大量误报来自备份软件、文件服务器运维与域控 SYSVOL/NETLOGON 复制；应结合源主机角色白名单，不按单条事件定论。

## 判据、误报与调优

- 判据：非授权源 IP 在短时间内访问多个主机的 `ADMIN$`/`C$`，或访问 `IPC$` 中远程服务管理管道并紧随 7045/4688，判为高可疑横向移动；单台跳板机对多主机的 445 连接数突增可作为前置线索。
- 误报：域控复制访问 SYSVOL/NETLOGON、软件分发与补丁管理、备份代理、运维堡垒机与自动化配置管理工具；NetBIOS 137–138 广播在现代网络中也可能来自旧设备发现。
- 调优：先按源主机角色（域控/运维跳板/备份/普通终端）建立 445 访问基线，对普通终端发起管理共享访问单独告警；签名/版本基线按「服务器角色 + 客户端类型」分层，例外设备登记变更单与整改期限；加密 SMB3 环境下优先依赖主机审计事件。

## 对应事件与日志字段

- Windows 安全日志（`<LOG_PATH>`）：`<EVENT_ID>` 5140（已访问网络共享，字段 `ShareName`、`UserName`、`IpAddress`）、5145（已检查网络共享对象，字段 `ShareName`、`RelativeTargetName`、`ObjectName`、`AccessMask`、`IpAddress`）、5142/5143/5144（共享创建/修改/删除）、4624（登录类型 3，`TargetUserName`、`IpAddress`、`LogonType`）、4688（进程创建）、4662（目录对象操作）；System 日志 7045（服务已安装，字段 `ServiceName`、`ServiceFileName`、`ServiceAccount`）。
- Zeek `smb.log`（`<LOG_PATH>`）：`ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`action`、`share`、`path`、`service`、`named_pipe`（字段存在性按版本核对）。
- Suricata EVE JSON（`<LOG_PATH>/eve.json`）：`event_type="smb"`、`timestamp`、`src_ip`、`src_port`、`dest_ip`、`dest_port`、`smb.command`、`smb.status`、`smb.share`、`smb.filename`、`smb.named_pipe`、`smb.user`、`smb.domain`、`alert.signature_id`。
- 网络侧无 Windows 事件编号，`<EVENT_ID>` 用于 Windows 事件占位；NetBIOS 与 SMB 端口：137–138/udp（名称服务/数据报）、139/tcp（会话服务）、445/tcp（SMB over TCP）。

## 来源与许可

- 来源：Microsoft Learn，Windows 安全审计事件 5140 <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-5140>、5145 <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-5145>、SMB 签名与加密文档 <https://learn.microsoft.com/en-us/windows-server/storage/file-server/smb-security>；Zeek Project，logging framework <https://docs.zeek.org/en/current/frameworks/logging.html>；Open Information Security Foundation，Suricata 8.0.2 SMB 规则关键字 <https://docs.suricata.io/en/suricata-8.0.2/rules/smb-keywords.html>。版本：Windows Server 2016+/Windows 10/11、Zeek 6.x–7.x、Suricata 8.0.2；取得时间：2026-12-24；许可：Microsoft 文档按其站点使用条款提供、Zeek/Suricata 文档许可见库内登记（Suricata 文档单独许可待核对），仅作事实核对；本卡自写规则采用 MIT；适用条件：授权主机与网段的只读审计与规则设计。
- 项目补写部分：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[流量基线](流量基线.md)、[DNS异常](DNS异常.md)、[TLS指纹](TLS指纹.md)。

## 证据状态

证据状态：文档核对。事件号、SMB 配置属性与规则关键字按官方文档核对，未在隔离靶场执行横向复现或验证规则命中。
