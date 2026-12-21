# SMB 共享批量枚举（R-SCN-18）

- 适用系统与版本：实测 smbmap v1.10.7、enum4linux 0.9.1、nxc（Kali Rolling 2026.3，WSL2）。
- 前提：445 可达；匿名/来宾或有效凭据。
- 占位符：`<TARGET_IP>`、`<USER>`、`<PASSWORD>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run2.txt` 第 111–210 行）。

## 共享权限清单

```bash
# 匿名逐共享列权限
smbmap -H <TARGET_IP>
# 带凭据
smbmap -H <TARGET_IP> -u <USER> -p <PASSWORD>
# 递归列某个共享内的文件：-s 选共享，-r 指定目录（-R 不存在）
smbmap -H <TARGET_IP> -u <USER> -p <PASSWORD> -s public -r .
```

实测（`run2.txt` 119–137 行）：

| 共享 | 匿名 | 认证后 |
| --- | --- | --- |
| public | READ ONLY | READ ONLY |
| finance | NO ACCESS | READ ONLY |
| IPC$ | NO ACCESS | NO ACCESS |

判读：`NO ACCESS` 与共享不存在不同，后者不会出现在列表中。权限列只反映本次会话身份；匿名与认证各跑一次并保存，差异即权限提升点。`-R public` 被拒（`unrecognized arguments`），正确参数是 `-r` 与 `-s`。

## 用户与共享组合

```bash
# enum4linux 只做用户 + 共享
enum4linux -U -S <TARGET_IP>
# nxc 一次给出版本、签名、空会话与用户
nxc smb <TARGET_IP> -u <USER> -p <PASSWORD> --users
```

实测（`run2.txt` 152–162、200–210 行）：enum4linux 给出 `alice`(RID 0x3e8)、`bob`(0x3e9) 与 `public`/`finance`/`IPC$`；nxc 给出 `[*] Unix - Samba (name:LABSMB) (domain:localdomain) (signing:True) (SMBv1:None) (Null Auth:True)` 与 `[*] Enumerated 2 local users: LABSMB`。

## 失败输出与下一分支

- 全部 `NO ACCESS`：确认凭据有效（换一个共享的 `smbclient -c ls` 交叉验证），再核查服务端 restrict anonymous。
- 大量共享同名项/同名路径：跨主机去重时以 `(`主机, 共享, 路径, 权限`)` 为主键。
- 出现可写共享：记录为高价值，转机制正文 [SMB 共享与认证](../../身份权限/凭据获取与身份攻击/NTLM与认证中继/README.md) 与 [文件与历史记录凭据搜索](../../身份权限/凭据获取与身份攻击/文件与历史记录凭据搜索-T1552.md)。
- 无 SMB 服务：返回 [nmap端口扫描](nmap端口扫描.md) 复核端口状态。

## 对应检测观测

- 单来源在短时间内对每个共享执行 `ls`/列表请求（smbmap 默认会枚举所有共享）。
- SAMR/LSA 管道查询（enum4linux/nxc 的 `--users`）。
- `NT_STATUS_LOGON_FAILURE` 频繁出现说明口令尝试。

## 来源与许可

- smbmap v1.10.7、enum4linux 0.9.1、nxc 实测；许可按各自上游仓库。
- 靶场输出在 `work/redteam/lab-20261222/raw/run2.txt`（本地，被 `.gitignore` 忽略）。
