# BloodHound CE 与旧版采集器（R-TRAP-04）

- 服务：AD 攻击路径采集（BloodHound CE / Legacy 采集器、SharpHound） ｜ 端口：389/tcp、636/tcp（LDAP/LDAPS）、445/tcp（SMB/会话枚举）、7687/tcp（Neo4j，可选） ｜ 动作：区分两套采集器、采集域对象与 ACL 数据 ｜ 工具：`bloodhound-python`、`bloodhound-ce-python`、`SharpHound.exe`、`dpkg` ｜ 适用系统与版本：bloodhound.py 1.9.x（LEGACY）、bloodhound-ce-python 1.9.x、SharpHound 2.17.x、Neo4j 4.4.x、AzureHound 3.1.x（Kali Rolling 验证） ｜ 前提：需要域用户凭据或匿名 LDAP；采集器输出需导入对应版 BloodHound（CE 与 Legacy 数据结构不兼容） ｜ 占位符：`<DOMAIN>`、`<USER>`、`<PASS>`、`<TARGET_IP>`、`<OUT_ZIP>` ｜ 证据状态：靶场实测

## 两套采集器的区分

`bloodhound-python --help | head -3`
条件：需要确认安装的是 Legacy 还是 CE 的 Python 采集器时使用。
作用：取帮助开头几行，Legacy 版首段为 `Python based ingestor for BloodHound LEGACY`。
`bloodhound-ce-python --help | head -3`
条件：需要确认 CE 版 Python 采集器的入口名时使用。
作用：CE 版首段为 `Python based ingestor for BloodHound Community Edition`。
`bloodhound-python --version 2>&1 | head -3`
条件：需要核对 Legacy 版版本号时使用。
作用：`--version` 写 stderr 时被 `2>&1` 合并；该版本不实现 `--version` 时只打印 usage，忽略即可。
`bloodhound-ce-python --version 2>&1 | head -3`
条件：需要核对 CE 版采集器版本号时使用。
作用：同上，输出 CE 版版本。
`dpkg -l | grep -i -E 'bloodhound|sharphound'`
条件：需要查看 Kali 包中安装的全部相关组件与版本时使用。
作用：`grep -iE` 忽略大小写匹配包名，包含 `bloodhound`、`bloodhound-ce-python`、`bloodhound.py`、`sharphound`、`neo4j`、`azurehound` 等。
`ls /usr/share/sharphound`
条件：需要确认 Windows 采集器文件是否随包提供时使用。
作用：常见内容为 `SharpHound.exe`、`SharpHound.exe.config`、`SharpHound.pdb`、`SharpHound.ps1`。

判读：两个 Python 采集器并列安装时帮助描述不同、参数集合一致：`-c/--collectionmethod`、`-d/--domain`、`-u/--username`、`-p/--password`、`--hashes`、`-k`、`--auth-method {auto,ntlm,kerberos}`、`-ns/--nameserver`、`-dc`、`-gc`、`--zip`、`--use-ldaps`、`-op PREFIX_NAME`。

## 采集命令

`bloodhound-ce-python -d <DOMAIN> -u <USER> -p '<PASS>' -ns <TARGET_IP> -c All --zip`
条件：使用 CE 版采集器且输出要导入 CE 版 BloodHound 时使用。
作用：`-d` 目标域，`-u`/`-p` 凭据，`-ns` 指定 DNS（指向域控），`-c All` 收集全部项，`--zip` 打包输出供 CE 导入。
`bloodhound-python -d <DOMAIN> -u <USER> -p '<PASS>' -ns <TARGET_IP> -c All --zip`
条件：需要旧版 BloodHound 4.x（Legacy）数据格式时使用。
作用：参数同 CE 版，产物格式为 Legacy。
`.\SharpHound.exe -c All --zipfilename <OUT_ZIP>`
条件：在 Windows 目标上做内存/磁盘采集、需要指定输出包名时使用。
作用：`-c All` 收集全部项，`--zipfilename` 指定输出 zip 文件名。

## 预期输出与失败分支

- 导入 CE 时报 JSON schema 不匹配/缺少 `meta` 字段：用了 `bloodhound-python`（LEGACY）的产物，改用 `bloodhound-ce-python`。
- `bloodhound-python --version` 无输出并打印 usage：该版本不实现 `--version`，忽略即可。
- 只装采集器没有 `bloodhound-ce` 图形客户端（`command -v bloodhound-ce` 无输出）：采集器只出数据，导入需单独部署 CE 服务。
- `-c All` 含 `LoggedOn` 之外的收集项；若 LDAP 超时先换 `-c DCOnly` 缩小范围。

## 对应检测观测

- LDAP 查询（4662）与大量对象属性枚举；SAMR/LSARPC 远程调用；`SharpHound.exe` 进程与 `-c All` 触发的 SMB 会话枚举。
- BloodHound 自带 `bh_owned`、`nxc` 的 `bh_owned` 模块会写 Neo4j。

## 来源与许可

- 项目自行补写（MIT）。依据工具帮助与包版本；工具许可按各自上游仓库。
