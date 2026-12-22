# netexec 与 crackmapexec（R-TRAP-02）

- 适用系统与版本：Kali Rolling 2026.3 WSL2；`nxc` / `netexec` 1.5.1（Codename: Yippie-Ki-Yay），`crackmapexec` 仍保留但输出大量 Python 3.12+ `SyntaxWarning`。
- 前提：无；远程使用需目标 445/TCP 等协议端口与凭据。
- 占位符：`<TARGET_IP>`、`<USER>`、`<PASSWORD>`、`<NTHASH>`。
- 证据状态：靶场实测（`work/redteam/lab-20261236/raw/run1.txt` 第 115–220 行；`run2.txt` 第 52–131 行；`run6.txt` 第 116–150 行）。

## 命令名与版本

```bash
nxc --version          # 1.5.1 - Yippie-Ki-Yay - Kali Linux
netexec --version      # 同一二进制，别名
crackmapexec --version # 旧命令，仍在，但会打印 SyntaxWarning
```

实测（`run1.txt:115-121`）：`nxc` 与 `netexec` 输出完全一致 `1.5.1 - Yippie-Ki-Yay - Kali Linux -`；`crackmapexec --version` 先打印 `SyntaxWarning: "\ " is an invalid escape sequence`（来自 `/usr/lib/python3/dist-packages/cme/cli.py:37`）和 `[*] First time use detected`（`run1.txt:119-122`）。

## 协议子命令与帮助

```bash
nxc --help | sed -n '1,30p'
nxc smb -h | sed -n '1,45p'
nxc winrm -h | grep -E -- '(-u |-p |-H |--local-auth|-d )'
crackmapexec smb -h | head -12
```

实测（`run1.txt:136-192`，`run2.txt:119-131`）：

- `nxc --help` 的子命令集合是 `{vnc,wmi,nfs,ssh,ldap,winrm,rdp,smb,mssql,ftp}`，版本块显示 `Version : 1.5.1` / `Codename: Yippie-Ki-Yay`。
- 常用参数前缀两代一致：`-u/-p`、`-H`（哈希）、`-d`（域）、`--local-auth`；`nxc smb` 有 `--shares`、`--sam [{secdump,regdump}]`、`--lsa [{secdump,regdump}]`、`--ntds [{drsuapi,vss}]`、`--users`、`--disks`、`--interfaces`、`--list-snapshots`。
- `crackmapexec smb -h` 的 `usage:` 是 `crackmapexec smb [-h] [-id CRED_ID ...] [-u USERNAME ...]`；`cme` 在 `run1.txt:202-220` 被大量 `SyntaxWarning` 穿插，第一眼容易误判为报错。

## 模块列表与命名差异

```bash
nxc smb -L 2>/dev/null            # 89 个模块
crackmapexec smb -L 2>/dev/null   # 40 个模块
```

实测（`run2.txt:52-91`，`run6.txt:116-139`）：

- `nxc` 按 LOW PRIVILEGE / HIGH PRIVILEGE 分组列出 89 个模块：`enum_av`、`gpp_privileges`、`ms17-010`、`petitpotam [REMOVED]`、`printerbug [REMOVED]`、`zerologon`、`shadowcoerce [REMOVED]`、`dfscoerce [REMOVED]`、`sccm-recon6`、`timeroast`、`drop-sc`、`slinky`、`gpp_password`、`spider_plus`、`backup_operator` 等。
- `crackmapexec` 只列出 40 个模块，且命名不同：`enum_avproducts`（新名 `enum_av`）、`gpp_autologin`、`lsassy`、`handlekatz`、`masky`、`empire_exec`、`met_inject`、`bh_owned` 等——旧文档里的 `-M enum_avproducts` 在新版 `nxc` 里应改成 `-M enum_av`。
- 模块选项用 `-o KEY=VALUE`，例如 `nxc smb <TARGET_IP> -u <USER> -p <PASSWORD> -M spider_plus -o OUTPUT_FOLDER=/tmp/spider`。

## 失败输出与下一分支

- `crackmapexec` 满屏 `SyntaxWarning`：不是目标错误，是旧代码在 Python 3.12+ 上的语法告警；换 `nxc` 即消失。
- `nxc: error: argument protocol: invalid choice`：协议子命令限定 `{vnc,wmi,nfs,ssh,ldap,winrm,rdp,smb,mssql,ftp}`，旧教程里的 `nxc rdp` 等需先确认本版是否支持。
- 模块不存在（`Module not found`）：旧名与新名不同（见上），用 `nxc <proto> -L` 查当前模块名。
- `-u`/`-p` 写成 `--user`/`--pass`：`nxc` 只认 `-u/-p` 与位置参数，长选项不存在。

## 对应检测观测

- 与 crackmapexec 相同：445/SMB 握手、NTLM 认证失败（4625）、LDAP 查询（4662）、WinRM 5985 登录（4624 类型 3）。
- 模块动作各有特征：`lsassy`/`handlekatz` 读 LSASS（Sysmon 10/进程访问），`spider_plus` 大量文件遍历，`zerologon`/`nopac` 大量 Netlogon/Kerberos 请求。

## 来源与许可

- 项目自行补写（MIT）。依据本机 `nxc 1.5.1`、`crackmapexec` 帮助与模块列表；原始输出 `work/redteam/lab-20261236/raw/run1.txt`、`run2.txt`、`run6.txt`。
