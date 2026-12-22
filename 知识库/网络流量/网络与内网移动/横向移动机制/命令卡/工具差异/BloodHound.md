# BloodHound CE 与旧版采集器（R-TRAP-04）

- 适用系统与版本：Kali Rolling 2026.3 WSL2；`bloodhound.py` 1.9.0（LEGACY 版）、`bloodhound-ce-python` 1.9.1、`sharphound` 2.17.1、`neo4j` 4.4.26（Kali 包）、`azurehound` 3.1.2。
- 前提：需要域用户凭据或匿名 LDAP；采集器输出需导入对应版 BloodHound（CE 与 Legacy 数据结构不兼容）。
- 占位符：`<DOMAIN>`、`<USER>`、`<PASSWORD>`、`<TARGET_IP>`。
- 证据状态：靶场实测（`work/redteam/lab-20261236/raw/run2.txt` 第 144–167 行；`run6.txt` 第 43–115 行）。

## 两套采集器的区分

```bash
# 两个 Python 采集器并列安装，帮助里的描述不同
bloodhound-python --help | head -3      # Python based ingestor for BloodHound LEGACY
bloodhound-ce-python --help | head -3   # Python based ingestor for BloodHound Community Edition
# 版本
bloodhound-python --version 2>&1 | head -3
bloodhound-ce-python --version 2>&1 | head -3
# 包与 Windows 采集器
dpkg -l | grep -i -E 'bloodhound|sharphound'
ls /usr/share/sharphound
```

实测（`run2.txt:144-167`，`run6.txt:43-115`）：

- `bloodhound-python --help` 第一段输出 `Python based ingestor for BloodHound LEGACY`；`bloodhound-ce-python --help` 输出 `Python based ingestor for BloodHound Community Edition`（`run6.txt:44-104`）。
- 两者参数集合一致：`-c/--collectionmethod`、`-d/--domain`、`-u/--username`、`-p/--password`、`--hashes`、`-k`、`--auth-method {auto,ntlm,kerberos}`、`-ns/--nameserver`、`-dc`、`-gc`、`--zip`、`--use-ldaps`、`-op PREFIX_NAME`。
- Kali 包版本：`bloodhound 9.8.0~rc3-0kali1`、`bloodhound-ce-python 1.9.1-0kali1`、`bloodhound.py 1.9.0-0kali1`、`sharphound 2.17.1-0kali1`、`neo4j 5.2.0+really4.4.26-0kali1`、`azurehound 3.1.2-0kali1`（`run2.txt:157-167`）。
- `/usr/share/sharphound` 内容：`SharpHound.exe`、`SharpHound.exe.config`、`SharpHound.pdb`、`SharpHound.ps1`（`run6.txt:111-115`）。

## 采集命令

```bash
# CE 采集器：输出 zip 与 CE 导入器匹配
bloodhound-ce-python -d <DOMAIN> -u <USER> -p '<PASSWORD>' -ns <TARGET_IP> -c All --zip
# Legacy 采集器（旧版 BloodHound 4.x 数据格式）
bloodhound-python -d <DOMAIN> -u <USER> -p '<PASSWORD>' -ns <TARGET_IP> -c All --zip
# Windows 目标内存采集：SharpHound
.\SharpHound.exe -c All --zipfilename lab_ce.zip
```

## 失败输出与下一分支

- 导入 CE 时报 JSON schema 不匹配/缺少 `meta` 字段：用了 `bloodhound-python`（LEGACY）的产物，改用 `bloodhound-ce-python`。
- `bloodhound-python --version` 无输出并打印 usage（`run6.txt:43-46`）：该版本不实现 `--version`，忽略即可。
- 本机 `bloodhound-ce` 图形客户端不存在（`command -v bloodhound-ce` → MISSING，`run2.txt:158`），采集器只出数据，导入需单独部署 CE 服务。
- `-c All` 含 `LoggedOn` 之外的收集项；若 LDAP 超时先换 `-c DCOnly` 缩小范围。

## 对应检测观测

- LDAP 查询（4662）与大量对象属性枚举；SAMR/LSARPC 远程调用；`SharpHound.exe` 进程与 `-c All` 触发的 SMB 会话枚举。
- BloodHound 自带 `bh_owned`、`nxc` 的 `bh_owned` 模块会写 Neo4j。

## 来源与许可

- 项目自行补写（MIT）。依据本机帮助与 dpkg 版本；原始输出 `work/redteam/lab-20261236/raw/run2.txt`、`run6.txt`。
