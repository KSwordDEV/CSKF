# nmap NSE 脚本（R-SCN-05）

- 服务：NSE 脚本驱动的服务探测与枚举（SMB、LDAP、SNMP、DNS 等） ｜ 端口：`<PORT>`（脚本对应的服务端口，如 445、161/udp、53、389） ｜ 动作：按分类/名称选择 NSE 脚本并传参执行，查看脚本帮助与错误 ｜ 工具：`nmap`（NSE）、`smbclient`、`ldapsearch` ｜ 适用系统与版本：nmap 7.9x（Kali Rolling，核对 7.991），脚本库 `/usr/share/nmap/scripts` ｜ 前提：目标在授权范围内；`safe` 类影响很小，`intrusive`/`brute` 会触发大量请求，需确认授权允许 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<COMMUNITY>`、`<USER>`、`<PASS>` ｜ 证据状态：靶场实测

## 选择脚本与看帮助

`nmap -sT -p <PORT> --script safe <TARGET_IP>`
条件：想以低风险方式获取端口脚本信息时使用；按分类选择而非指定脚本名。
作用：-sT 连接扫描，--script safe 运行该端口上所有 safe 分类脚本（逗号分隔可多选 default/vuln/discovery 等）。
`nmap -p 445 --script-help "smb-*"`
条件：需要查看某类或某个脚本的用法、参数与风险时使用；不连接目标。
作用：--script-help 输出匹配脚本（支持通配符）的说明与参数；此处匹配所有 `smb-` 前缀脚本。
`nmap -sT -p 445 --script "smb2-security-mode" <TARGET_IP>`
条件：需要检查 SMB2/3 签名是否强制时使用。
作用：按名字运行指定脚本，多个用逗号分隔；需要参数时用 `--script-args key=value,key2=value2`。

## 脚本参数与错误

`nmap -sU -p 161 --script "snmp-info" --script-args "snmp.community=<COMMUNITY>" <TARGET_IP>`
条件：需要对 SNMP 服务做脚本探测并指定 community 时使用；参数名区分点号与短横。
作用：-sU 走 UDP 161；--script-args 以 `脚本前缀.参数名=值` 传参（此处给 `snmp-info` 的 community）；参数写错时脚本静默跳过，需读 stderr/NSE 提示。

## 预期输出与失败分支

- `--script safe` 会同时运行预扫描类脚本（广播发现、targets-*），输出中可能出现 `broadcast-igmp-discovery`、`targets-sniffer` 等扫描机本地网段结果；这些不是目标信息，整理报告时应剔除。
- 脚本无输出但端口 `open`：脚本依赖的协议特性/管道/凭据不满足（如 SMB1/命名管道支持有限），或预扫描脚本缺参数；脚本无输出不等于端口关闭。可换 `-sV` 或独立工具（`smbclient`、`ldapsearch`）复核。
- `smb2-security-mode` 典型输出：`3.1.1: Message signing enabled but not required`；与 nxc 的 `signing:True` 表述不同（nxc 的 True 指会话支持签名）；判断 NTLM 中继看 `required` 与否，`signing enabled but not required` 是可中继线索。
- `ldap-rootdse` 未绑定即可返回 `namingContexts`、`supportedLDAPVersion`、`supportedSASLMechanisms` 等根 DSE 信息。
- `snmp-info` 典型输出：`enterprise: net-snmp` 或设备厂商、`engineIDData`、`snmpEngineBoots`、`snmpEngineTime`。
- `dns-zone-transfer` 预扫描需要 `dnszonetransfer.domain`（以及 `dnszonetransfer.server`）参数，缺少时打印 `NSE: [dns-zone-transfer] Skipping 'dns-zone-transfer' prerule, 'dnszonetransfer.server' argument is missing.`，这不是扫描失败。
- `SCRIPT ENGINE: ... ERROR` 或 `NSE: ... ERROR`：参数名或脚本拼写错误，用 `--script-help` 核对。
- 需要凭据的脚本（`smb-enum-shares`、`ldap-search`）：通过 `--script-args smbusername=<USER>,smbpassword=<PASS>` 传入，注意命令行历史与 shell history 不要留明文凭据。
- 需要更进一步的枚举：转 [LDAP查询](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/LDAP查询.md)、[SMB枚举](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/SMB枚举.md)。

## 对应检测观测

- 同一源 IP 在 `-sV` 类探针后紧跟脚本特色请求（如 SMB2 negotiate、LDAP rootDSE search、SNMP GET）。
- `--script safe` 的预扫描广播包（mDNS/IGMP）大量出现，来自扫描机而非目标。
- 脚本默认 UA/特征字符串（nmap NSE 的 HTTP 探测 UA）。

## 来源与许可

- nmap 7.9x NSE 实测，nmap 为 NPSL；Kali Rolling 靶场核对版本 7.991；项目自行补写，MIT 许可。
