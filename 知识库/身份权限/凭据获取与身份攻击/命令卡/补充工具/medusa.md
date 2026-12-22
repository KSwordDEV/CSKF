# medusa 口令测试（R-TOOL-02）

- 适用系统与版本：Linux；实测 medusa 2.3（Kali Rolling 2026.3，WSL2）。
- 前提：目标在授权范围内；注意账户锁定阈值与 `-t` 并发组合。
- 占位符：`<HOST>`、`<PORT>`、`<USER>`、`<USERS>`、`<PASSWORDS>`、`<PASSWORD>`。
- 证据状态：靶场实测（`work/redteam/lab-20261230/raw/run2.txt` 第 1–64 行、`run3.txt` 1–4 行）。

## SSH / FTP 口令测试

```bash
# -h 主机 -n 端口 -u 单用户 -P 口令字典 -M 模块 -t 并发任务数 -f 找到即停
medusa -h <HOST> -n <PORT> -u <USER> -P <PASSWORDS> -M ssh -t 2 -f
# 多用户名 + 单口令（喷洒）
medusa -h <HOST> -n <PORT> -U <USERS> -p <PASSWORD> -M ssh -t 2
# FTP；-e n 表示尝试空口令（anonymous 场景）
medusa -h <HOST> -n <PORT> -u <USER> -P <PASSWORDS> -M ftp -t 2 -f
medusa -h <HOST> -n <PORT> -u anonymous -e n -M ftp
```

实测（`run2.txt` 7、13、27 行）：`ACCOUNT FOUND: [ssh] Host: 127.0.0.1 User: labuser Password: <PASSWORD> [SUCCESS]`；FTP 匿名命中 `Password:  [SUCCESS]`（空口令）。

## 模块与失败分支

```bash
# 列出可用模块（ssh/ftp/rdp/smbnt/mysql/mssql/snmp/vnc/web-form 等 25 个）
medusa -d
```

- `-C <COMBO>` 组合文件报 `FATAL: Invalid combo file format.`（`run2.txt` 61–64 行）。判读：改用 `-u -P` 或 `-U -p` 两种独立形式，不要依赖组合文件。
- `-t` 越大越快但越容易触发锁定与限速；靶场回环上了 2 线程，`run2.txt` 每次 `ACCOUNT CHECK` 都在同一秒内完成。
- FTP 字典没含正确口令时只输出 `ACCOUNT CHECK`，不打印 `ACCOUNT FOUND`（`run2.txt` 16–22 行）——**没有 FOUND 就是没命中**。

## 对应检测观测

- SSH：sshd 日志 `Failed password for` 与 `Accepted password for`；OpenSSH 10.x 默认 `PerSourcePenalties authfail:5` 会在多次失败后断连来源（见 [ssh-audit.md](ssh-audit.md)）。
- FTP/HTTP：服务端访问日志中的连续 530 / 401。

## 来源与许可

- medusa 2.3（Foofus Networks），GPL-2.0；原始输出 `work/redteam/lab-20261230/raw/run2.txt`。
