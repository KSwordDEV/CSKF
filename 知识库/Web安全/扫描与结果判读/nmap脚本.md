# nmap NSE 脚本（R-SCN-05）

- 适用系统与版本：实测 nmap 7.991，脚本库 `/usr/share/nmap/scripts` 共 612 个 `.nse` 文件（Kali Rolling 2026.3，WSL2）。
- 前提：目标在授权范围内；`safe` 类脚本影响很小，`intrusive`/`brute` 会触发大量请求，需确认授权允许。
- 占位符：`<TARGET_IP>`、`<PORT>`、`<COMMUNITY>`、`<USER>`、`<PASSWORD>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run3.txt` 第 44–150 行、`raw/run3b.txt`）。

## 选择脚本与看帮助

```bash
# 按分类运行：safe/default/vuln/discovery 等，逗号分隔可多选
nmap -sT -p <PORT> --script safe <TARGET_IP>
# 查看某类脚本的帮助（支持通配符）
nmap -p 445 --script-help "smb-*"
# 指定脚本名，多个用逗号；需要参数时用 --script-args key=value,key2=value2
nmap -sT -p 445 --script "smb2-security-mode" <TARGET_IP>
```

实测（`run3.txt` 第 86–106 行）：

- `--script safe` 会同时运行预扫描类脚本（广播发现、targets-*），在 WSL 上输出了 `broadcast-igmp-discovery`、`targets-sniffer` 等本地网段结果；这些不是目标信息，整理报告时应剔除。
- `smb-os-discovery,smb-enum-shares` 对 `127.0.0.1:445` 无输出：OpenSSH/Samba 靶场对该脚本依赖的 SMB1/管道支持有限。脚本无输出不等于端口关闭，端口状态是 `open`。
- `smb2-security-mode` 有输出：`3.1.1: Message signing enabled but not required`。注意这与 `nxc` 打印的 `signing:True` 表述不同：nmap 说「启用但不强制」，nxc 的 True 指会话支持签名。NTLM 中继看的是「required」与否，以 `signing enabled but not required` 作为可中继线索。
- `ldap-rootdse` 返回 `namingContexts: dc=lab,dc=local`、`supportedLDAPVersion: 3`、`supportedSASLMechanisms: SCRAM-SHA-512/384/256/224/1`。这些信息无需绑定即可读取。
- `snmp-info`（`--script-args snmp.community=labro`）返回 `enterprise: net-snmp`、`engineIDData`、`snmpEngineBoots: 1`、`snmpEngineTime: 9m46s`（run3b.txt 第 39–53 行）。
- `dns-zone-transfer` 预扫描需要 `dnszonetransfer.domain` 参数，缺参数会打印 `Skipping ... prerule` 并非失败；补齐参数后用 `dnszonetransfer.server` 指定服务器（本批未跑成功，留为文档核对）。

## 脚本参数与错误

```bash
# 正确写法：--script-args 内逗号分隔，nmap 的参数名区分点号与短横
nmap -sU -p 161 --script "snmp-info" --script-args "snmp.community=<COMMUNITY>" <TARGET_IP>
```

实测错误（`run3.txt` 第 108–117 行）：`NSE: [dns-zone-transfer] Skipping 'dns-zone-transfer' prerule, 'dnszonetransfer.server' argument is missing.`；只给 server 还缺 `dnszonetransfer.domain`（run3b.txt 第 3–4 行）。参数名出错时脚本静默跳过，必须读 stderr/NSE 提示。

## 失败输出与下一分支

- 脚本无输出但端口 `open`：脚本依赖的服务特性不满足（版本、协议、凭据）；换 `-sV` 或独立工具（如 `smbclient`、`ldapsearch`）复核。
- `SCRIPT ENGINE: ... ERROR`：参数名或脚本拼写错误，用 `--script-help` 核对。
- 需要凭据的脚本（`smb-enum-shares`、`ldap-search`）：通过 `--script-args smbusername=...,smbpassword=...` 传入，注意命令行历史不要留明文。
- 需要更进一步枚举：转 [LDAP查询](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/LDAP查询.md)、[SMB枚举](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/SMB枚举.md)。

## 对应检测观测

- 同一源 IP 在 `-sV` 类探针后紧跟脚本特色请求（如 SMB2 negotiate、LDAP rootDSE search、SNMP GET）。
- `--script safe` 的预扫描广播包（mDNS/IGMP）大量出现，来自扫描机而非目标。
- 脚本默认 UA/特征字符串（`nmap` NSE 的 HTTP 探测 UA）。

## 来源与许可

- nmap 7.991 NSE 实测；nmap 为 NPSL。
- 靶场原始输出在 `work/redteam/lab-20261222/raw/run3.txt`、`run3b.txt`（本地，被 `.gitignore` 忽略）。
