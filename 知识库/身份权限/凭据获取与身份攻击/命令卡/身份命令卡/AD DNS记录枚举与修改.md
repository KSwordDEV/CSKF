# AD DNS 记录枚举与授权修改（R-KALI-176）

- 服务：Active Directory 集成 DNS（DomainDnsZones/ForestDnsZones/System 分区） ｜ 端口：389/tcp（LDAP）、636/tcp（LDAPS）、53/tcp+udp（DNS） ｜ 动作：枚举 AD DNS 区域与记录，按授权修改/删除 A 记录 ｜ 工具：`adidnsdump`（PyPI 1.5.0）、`dnstool`（Kali `krbrelayx` 包） ｜ 适用系统与版本：Kali Rolling 的 `krbrelayx 0.0~git20261023.dd22943-0kali2`（提供 `/usr/bin/dnstool`）；`adidnsdump 1.5.0`（PyPI，Kali 源无包，依赖 Impacket 与 dnspython） ｜ 前提：仅限书面授权与隔离 AD 靶场；普通域用户默认可枚举大部分 AD DNS 记录，修改需要目录写权限；记录改动会影响解析，操作前备份目标记录并记录 TTL ｜ 占位符：`<DC_IP>`、`<DC_HOST>`、`<DOMAIN>`、`<USER>`、`<PASS>`、`<ZONE>`、`<RECORD>`、`<IP>`、`<OUTFILE>` ｜ 证据状态：文档核对

## adidnsdump 区域与记录枚举

`adidnsdump -u '<DOMAIN>\<USER>' -p '<PASS>' <DC_IP>`
条件：已获授权的域账户需要枚举 AD 集成 DNS 记录时使用；普通认证用户通常即可读取，匿名绑定是否可用取决于目录策略。
作用：默认枚举 DomainDnsZones 并写入当前目录 `records.csv`（`--outfile` 可改）；输出类似区域传送的记录清单，包含名称、类型与数据；`-v`/`-d` 增加详细/调试输出。
`adidnsdump -u '<DOMAIN>\<USER>' -p '<PASS>' --print-zones <DC_IP>`
条件：需要先确认区域名称、分区或存在哪些 DNS 区域时使用；`--forest` 查 ForestDnsZones、`--legacy` 查 System 分区。
作用：只列出 DNS 区域不导出记录；配合 `--zone <ZONE>` 可限定区域，`--ssl` 走 LDAPS，`-k`/`-dc-ip`/`-aesKey` 支持 Kerberos。
`adidnsdump -u '<DOMAIN>\<USER>' -p '<PASS>' --forest --include-tombstoned -r --dns-tcp --outfile <OUTFILE> <DC_HOST>`
条件：需要林级区域、已删除（tombstone）记录或经代理/隧道传输时使用；`-r` 会通过 DNS 解析隐藏记录，产生额外查询流量。
作用：`--forest` 切到 ForestDnsZones、`--include-tombstoned` 包含已删除记录、`--dns-tcp` 强制 DNS over TCP（proxychains 场景常需要）、`--outfile` 指定输出；结果可能包含历史主机名与网段信息，按敏感数据保护。
`adidnsdump -u '<DOMAIN>\<USER>' -p '<PASS>' --zone <ZONE> --ssl --srv --outfile <OUTFILE> <DC_HOST>`
条件：已知区域名并需要 SRV 记录或 LDAPS 连接时使用；`--sslprotocol` 可指定 TLS 版本。
作用：`--zone` 限定区域、`--ssl` 使用 LDAPS、`--srv` 尝试解析 SRV 记录；`--dcfilter` 可切换识别记录类型的过滤条件，兼容不同域控实现。

## dnstool 记录查询与修改

`dnstool <DC_IP> -u '<DOMAIN>\<USER>' -p '<PASS>' -r <RECORD> -a query`
条件：需要查询单条 A 记录、确认当前值与 TTL 时使用；用户名必须带 `DOMAIN\` 前缀，否则工具直接退出。
作用：默认动作就是 `query`，`-t A` 是当前唯一支持的记录类型；输出记录名、类型、TTL 与地址；`-dc-ip`/`-dns-ip` 可分别指定 LDAP 与 DNS 服务器。
`dnstool <DC_IP> -u '<DOMAIN>\<USER>' -p '<PASS>' -r <RECORD> -a add -d <IP> --ttl 180`
条件：授权测试需要用新 A 记录验证 AD DNS 写入与解析影响时使用；先确认 `<RECORD>` 不存在或允许重复。
作用：在 DomainDnsZones 中创建 A 记录，`-d` 是 IPv4 地址、`--ttl` 默认 180 秒；同名记录已存在时加 `--allow-multiple` 才允许多值，否则会报冲突。
`dnstool <DC_IP> -u '<DOMAIN>\<USER>' -p '<PASS>' -r <RECORD> -a modify -d <IP>`
条件：需要修改已存在 A 记录的地址时使用；修改前用 `-a query` 保存原值，测试后改回。
作用：替换目标记录的地址数据；权限不足时返回 LDAP 错误，记录不存在时报找不到对象；`--forest`/`--legacy`/`--zone` 决定在哪个分区查找。
`dnstool <DC_IP> -u '<DOMAIN>\<USER>' -p '<PASS>' -r <RECORD> -a remove`
条件：需要把测试记录标记为待清理或从 LDAP 删除时使用；`remove` 是标记清理，`ldapdelete` 才直接删除对象，`resurrect` 用于恢复 tombstone 记录。
作用：按动作语义修改记录状态；删除后仍可能受 DNS 缓存与 AD 复制延迟影响，需在授权靶场用 `query` 与解析结果复核。

## 预期输出与失败分支

- `adidnsdump` 不在 Kali 源（pkg.kali.org 返回 404），需 `pip install adidnsdump` 或按固定源码安装；依赖 Impacket 与 dnspython，Python 3.x；装错环境会报模块导入错误。
- `adidnsdump` 默认写 `records.csv`，`-r` 解析隐藏记录会产生额外 DNS 流量并可能很慢；`--dns-tcp` 在 proxychains/隧道场景更稳定；`--include-tombstoned` 结果含历史数据，不能当作当前有效记录。
- `dnstool` 不是 Impacket 自带命令（Impacket 0.13.1 的 examples 中没有 dnstool，只有 `tstool.py`），它由 Kali `krbrelayx` 包提供为 `/usr/bin/dnstool`；任务清单中的 `impacket-dnstool` 应更正为 `dnstool`。
- `dnstool` 只支持 A 记录，用户名必须是 `DOMAIN\username`；`add` 需要区域/记录创建权限，`modify`/`remove`/`ldapdelete` 需要对应写权限，权限不足会返回 LDAP 错误；`--allow-multiple` 会改变同名记录语义，默认不要开。
- 记录修改会影响域名解析、Kerberos SPN 定位与后续横向；只在隔离靶场操作，先记录原值、TTL 与查询结果，测试后恢复并清理 `records.csv`/`<OUTFILE>`。
- AD DNS 的默认 ACL 随域与区域配置不同，普通用户能否创建记录不能一概而论；应以 `dnstool -a query` 与目录 ACL 核对结果为准，不把“能读”当成“能写”。

## 对应检测观测

- LDAP 侧：对 `DC=DomainDnsZones`/`DC=ForestDnsZones` 的大量搜索、区域枚举与记录写入会出现在目录审计（4662/5136）与 LDAP 服务日志；1644 昂贵搜索事件（若启用）可辅助发现全量枚举。
- DNS 侧：`adidnsdump -r`/`--srv` 会产生额外解析查询；新增/修改记录后，域内主机的解析结果与 DNS 服务器日志、AD 复制流量会变化；异常新记录指向非授权 IP 是重点线索。
- 主机侧：`adidnsdump`/`dnstool` 进程与命令行（含 `-u`、`-p`、`-a add/modify`）在 auditd/EDR 中可见；`records.csv` 等输出文件是敏感数据落盘痕迹。
- ATT&CK：AD DNS 记录枚举与内网资产发现对应 T1018（Remote System Discovery）；记录篡改可配合 T1557（Adversary-in-the-Middle）影响解析。检测映射见 [网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)，同目录域控发现见 [域控发现](域控发现.md)。

## 来源与许可

- 项目自行补写，MIT 许可；本卡证据状态为 `文档核对`，未连接真实 AD/LDAP/DNS，未新增或修改任何记录。
- `adidnsdump 1.5.0`：上游 `dirkjanm/adidnsdump` master 提交 `c6bff9a9cc`（2026-10-23），MIT；按 `README.md` 与 `adidnsdump/dnsdump.py` 的 argparse（`-u`/`-p`/`--forest`/`--legacy`/`--zone`/`--print-zones`/`-v`/`-d`/`-r`/`--dns-tcp`/`--include-tombstoned`/`--ssl`/`-k`/`-dc-ip`/`--outfile` 等）核对；PyPI 版本 1.5.0，Kali 包页 404。
- `dnstool`：Kali `krbrelayx 0.0~git20261023.dd22943-0kali2`（deb SHA-256 `836076cc119940ef4cdb20c164e14f91f45a6e9b946767188d66c83541fc70e8`），`/usr/bin/dnstool` 包装 `/usr/share/krbrelayx/dnstool.py`；上游 `dirkjanm/krbrelayx` 提交 `dd2294331a`，按 `dnstool.py` 的 `-a add|modify|query|remove|resurrect|ldapdelete`、`-r`/`-d`/`-t A`/`--ttl` 核对。
- 勘误：Impacket 0.13.1 `examples/` 无 dnstool（仅有 `tstool.py`），`impacket-dnstool` 不是有效命令；应使用 Kali `krbrelayx` 提供的 `dnstool`。
- 取得 2027-01-01 UTC；适用条件：授权 AD 靶场，其他版本的参数与默认值需按本机 `-h` 复核。
