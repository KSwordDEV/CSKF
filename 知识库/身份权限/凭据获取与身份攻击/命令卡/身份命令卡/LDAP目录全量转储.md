# LDAP 目录全量转储（R-KALI-175）

- 服务：Active Directory LDAP/Global Catalog ｜ 端口：389/tcp（LDAP）、636/tcp（LDAPS）、3268/3269/tcp（Global Catalog） ｜ 动作：全量导出域用户/组/计算机/策略/信任，或只枚举用户列表 ｜ 工具：`ldapdomaindump`、`impacket-GetADUsers`、`nxc ldap` ｜ 适用系统与版本：Kali Rolling 的 Impacket 0.13.1、NetExec 1.5.1；`ldapdomaindump 0.10.0`（PyPI，Kali 源无包） ｜ 前提：仅限书面授权与隔离 AD 靶场；已有可读域账户（匿名仅在允许时）；LDAP 签名/通道绑定与账户权限决定可见范围；输出含域拓扑与账户信息，按敏感数据保护 ｜ 占位符：`<DC_IP>`、`<DOMAIN>`、`<USER>`、`<PASS>`、`<HASH>`、`<OUTPUT_DIR>`、`<OUTPUT_FILE>`、`<TARGET_USER>`、`<DELIMITER>` ｜ 证据状态：文档核对

## ldapdomaindump 全量转储

`ldapdomaindump -u '<DOMAIN>\<USER>' -p '<PASS>' <DC_IP> -o <OUTPUT_DIR>`
条件：已获授权的域账户可读目录，且需要一次导出用户/组/计算机/策略/信任时使用；`-u` 为空可尝试匿名，但返回范围通常受限。
作用：默认 NTLM 认证，连接 `<DC_IP>` 的 LDAP；在 `<OUTPUT_DIR>` 生成 `domain_users`、`domain_groups`、`domain_computers`、`domain_policy`、`domain_trusts` 及 `domain_users_by_group`、`domain_computers_by_os` 的 HTML/JSON/grep 三种格式；`-o` 省略时写入当前目录。
`ldapdomaindump -u '<DOMAIN>\<USER>' -p '<HASH>' ldaps://<DC_IP> -o <OUTPUT_DIR> --no-html -m`
条件：目标只允许 LDAPS、或需要减小内存/流量占用时使用；`<HASH>` 为 `LMHASH:NTHASH` 格式，不是 NT 哈希单值。
作用：`ldaps://` 启用 TLS；`-p` 接受口令或 `LM:NTLM` 哈希（ldap3 ≥1.3.1）；`--no-html` 只保留 JSON/grep，`-m`/`--minimal` 只查询最小属性集以降低大域内存占用。
`ldapdomaindump -u '<DOMAIN>\<USER>' -at SIMPLE -p '<PASS>' <DC_IP> --no-grep --grouped-json`
条件：目标不支持 NTLM 认证、需要 SIMPLE 绑定或要分组 JSON 时使用；SIMPLE 会把口令以明文形式交给 LDAP 绑定，必须走 LDAPS 或隔离链路。
作用：`-at SIMPLE` 切换认证类型；`--no-grep` 关闭 tab 分隔输出，`--grouped-json` 额外生成分组 JSON（默认关闭，文件可能很大）；`-d <DELIMITER>` 可改 grep 输出分隔符。

## Impacket GetADUsers 用户列表

`impacket-GetADUsers <DOMAIN>/<USER>:<PASS> -all -dc-ip <DC_IP>`
条件：只需要快速列出域用户及其邮箱/口令时间/最后登录时使用；目标 LDAP 可达且账户有读权限。
作用：默认只返回有邮箱且启用的账户，`-all` 才包含无邮箱与禁用账户；输出列为 `Name`、`Email`、`PasswordLastSet`、`LastLogon`，`<never>` 表示从未设置/登录；`-dc-ip` 指定域控 IP，`-dc-host` 指定主机名。
`impacket-GetADUsers <DOMAIN>/<USER> -hashes <HASH> -dc-ip <DC_IP> -all`
条件：已有 NT 哈希且目标允许 NTLM/LDAP 认证时使用；`<HASH>` 为 `LMHASH:NTHASH`。
作用：用哈希代替口令；口令提示可用 `-no-pass` 抑制；Kerberos 场景用 `-k`（读取 ccache）与 `-aesKey`，目标格式仍需 `DOMAIN/USER`。
`impacket-GetADUsers <DOMAIN>/<USER>:<PASS> -user <TARGET_USER> -dc-ip <DC_IP>`
条件：只查单个账户（含禁用账户时加 `-all`）时使用；`-user` 是 sAMAccountName。
作用：把 LDAP 过滤限定到指定用户；账户不存在或无权限时无输出，需与 `nxc`/ldapsearch 交叉核对，不能直接判定账户不存在。

## NetExec LDAP 用户枚举

`nxc ldap <DC_IP> -u <USER> -p '<PASS>' --users`
条件：已安装 NetExec 1.5.1、需要按行枚举域用户并与其他协议结果对照时使用。
作用：通过 LDAP 查询域用户并打印；`--users` 后可跟用户名列表限定范围；同时可加 `--groups`、`--ous` 查看组与 OU，`--admin-count`/`--pass-not-required`/`--pass-never-expires` 做属性筛选。
`nxc ldap <DC_IP> -u <USER> -p '<PASS>' --users-export <OUTPUT_FILE>`
条件：需要把用户列表落盘供后续比对时使用；输出文件含账户信息，按敏感材料保护并在测试后清理。
作用：把枚举结果写入 `<OUTPUT_FILE>`；`--users` 与 `--users-export` 可同时使用，导出格式按 NetExec 版本核对，跨版本字段可能变化。

## 预期输出与失败分支

- `ldapdomaindump` 不在 Kali 源（pkg.kali.org 404），需 `pip install ldapdomaindump` 或按固定源码安装；依赖 `ldap3 > 2.0`、`dnspython`，Python 3.6+；装错 Python 环境会报模块导入错误。
- `-p` 传哈希必须是 `LMHASH:NTHASH` 两段；只给 NT 哈希会被当作口令；`-at SIMPLE` 在明文 LDAP 上会暴露口令，优先 LDAPS。
- 匿名绑定或普通域用户只能读到目录允许的属性；LAPS/gMSA 等敏感属性需要额外权限，空结果不等于属性不存在；`-r` 会解析所有计算机 DNS，可能给域控带来高负载且 `DNSHostName` 可能过期。
- `GetADUsers` 默认过滤无邮箱/禁用账户，缺 `-all` 时结果偏少；`-dc-ip` 与 `-dc-host` 混用、Kerberos 的 `-k` 未配 ccache、哈希格式错误都会导致认证失败；`-user` 不存在时无输出。
- `nxc` 的 `--users` 是可选参数列表，空列表表示全量；`--users-export` 的文件名需可写；LDAP 签名/通道绑定强制时 NTLM 绑定会失败，需要 LDAPS 或 Kerberos。
- 输出文件包含账户、组、计算机、信任与策略信息，测试结束按授权范围删除 `<OUTPUT_DIR>`/`<OUTPUT_FILE>`，报告中只保留脱敏统计。

## 对应检测观测

- 域控 LDAP 查询：短时间大量 `objectCategory=user/computer/group` 搜索、全属性读取与分页（paged results）会出现在 LDAP 服务日志、1644 昂贵搜索事件（若启用）与网络流量中；389/636/3268/3269 的连接与查询次数可作为线索。
- 主机侧：`ldapdomaindump`/`impacket-GetADUsers`/`nxc` 进程与命令行（含 `-u`、`-p`、`--users`）在 auditd/EDR 中可见；导出的 `domain_*`/用户列表文件是敏感数据落盘痕迹。
- 账号与认证：4624/4625、4776 与 LDAP 绑定失败可对应认证尝试；Kerberos 场景看 4768/4769；NetExec 与 ldapdomaindump 的默认连接特征不同，需结合源 IP 与时间窗。
- ATT&CK：域账户枚举对应 T1087.002（Account Discovery: Domain Account），域组枚举对应 T1069.002（Permission Groups Discovery: Domain Groups），远程系统发现对应 T1018（Remote System Discovery）。检测映射见 [网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)，同目录账户枚举见 [域账户与SPN](域账户与SPN.md) 与 [组成员枚举](组成员枚举.md)。

## 来源与许可

- 项目自行补写，MIT 许可；本卡证据状态为 `文档核对`，未连接真实 AD/LDAP，未导出目录数据。
- `ldapdomaindump 0.10.0`：上游 `dirkjanm/ldapdomaindump` master 提交 `d559463eb2`（2025-04-06），MIT；按 `README.md` 与 `ldapdomaindump/__init__.py` 的 argparse（`-u`/`-p`/`-at`/`-o`/`--no-html`/`--no-json`/`--no-grep`/`--grouped-json`/`-d`/`-r`/`-n`/`-m`）及输出文件清单核对；PyPI 版本 0.10.0，Kali `pkg.kali.org/pkg/ldapdomaindump` 返回 404。
- Impacket 0.13.1（Kali `python3-impacket 0.13.1-1`，deb SHA-256 `7a3b9e8db1b3d61b7204d8ffa395ceb8e796cb77fa5358570bdf58dfa9924cde`）：`examples/GetADUsers.py` 的 `-all`/`-user`/`-dc-ip`/`-dc-host`/`-hashes`/`-no-pass`/`-k`/`-aesKey` 与输出列。
- NetExec 1.5.1（Kali `1.5.1-0kali2`）：`nxc/protocols/ldap/proto_args.py` 的 `--users`、`--users-export`、`--groups`、`--ous`、`--admin-count` 等参数。
- 取得 2027-01-01 UTC；适用条件：授权 AD 靶场，其他版本的参数、输出字段与默认过滤需按本机 `-h` 复核。
