# netexec 与 crackmapexec（R-TRAP-02）

- 服务：netexec（nxc）与 crackmapexec（CME）多协议枚举/利用框架 ｜ 端口：445/tcp（SMB）、5985/5986/tcp（WinRM）、389/tcp（LDAP）、3389/tcp（RDP）、135/tcp（WMI）等 ｜ 动作：核对命令名、协议子命令、模块列表与参数差异 ｜ 工具：`nxc`/`netexec`、`crackmapexec` ｜ 适用系统与版本：netexec（nxc）1.5.x（Codename Yippie-Ki-Yay）、crackmapexec（CME）旧版（Kali Rolling 验证） ｜ 前提：远程使用需目标协议端口可达与有效凭据 ｜ 占位符：`<TARGET_IP>`、`<USER>`、`<PASS>`、`<HASH>` ｜ 证据状态：靶场实测

## 命令名与版本

`nxc --version`
条件：确认当前 netexec 版本与代号时使用。
作用：输出 `1.5.x - Yippie-Ki-Yay - ...` 形式的版本行。
`netexec --version`
条件：确认 `netexec` 是 `nxc` 的别名时使用。
作用：与 `nxc` 同一二进制，输出一致。
`crackmapexec --version`
条件：确认旧命令是否仍在以及输出差异时使用。
作用：先打印 `SyntaxWarning` 与 `[*] First time use detected`，再输出版本。

## 协议子命令与帮助

`nxc --help | sed -n '1,30p'`
条件：需要查看支持的协议子命令与版本块时使用。
作用：子命令集合为 `{vnc,wmi,nfs,ssh,ldap,winrm,rdp,smb,mssql,ftp}`，版本块显示 `Version : 1.5.x` / `Codename: Yippie-Ki-Yay`。
`nxc smb -h | sed -n '1,45p'`
条件：查看 SMB 子命令的认证、枚举与导出参数时使用。
作用：可见 `--shares`、`--sam [{secdump,regdump}]`、`--lsa [{secdump,regdump}]`、`--ntds [{drsuapi,vss}]`、`--users`、`--disks`、`--interfaces`、`--list-snapshots`。
`nxc winrm -h | grep -E -- '(-u |-p |-H |--local-auth|-d )'`
条件：只提取 WinRM 子命令的常用认证参数时使用。
作用：`grep -E` 过滤 `-u/-p/-H/--local-auth/-d` 相关行；常用参数前缀两代一致。
`crackmapexec smb -h | head -12`
条件：对照旧命令的帮助输出时使用。
作用：`usage:` 为 `crackmapexec smb [-h] [-id CRED_ID ...] [-u USERNAME ...]`；输出中会被大量 `SyntaxWarning` 穿插，第一眼容易误判为报错。

判读：`-u/-p` 为账号口令、`-H <HASH>` 为哈希、`-d` 指定域、`--local-auth` 用本机账号；`nxc` 只认 `-u/-p` 与位置参数，长选项 `--user`/`--pass` 不存在。

## 模块列表与命名差异

`nxc smb -L 2>/dev/null`
条件：需要查看新版 nxc 的 SMB 模块清单时使用。
作用：按 LOW PRIVILEGE / HIGH PRIVILEGE 分组列出模块（数量随版本增加），如 `enum_av`、`gpp_privileges`、`ms17-010`、`zerologon`、`sccm-recon6`、`timeroast`、`gpp_password`、`spider_plus`、`backup_operator` 等；`petitpotam`、`printerbug`、`shadowcoerce`、`dfscoerce` 等已标 `[REMOVED]`。
`crackmapexec smb -L 2>/dev/null`
条件：需要对照旧版 crackmapexec 的模块清单与命名差异时使用。
作用：模块更少且命名不同：`enum_avproducts`、`gpp_autologin`、`lsassy`、`handlekatz`、`masky`、`empire_exec`、`met_inject`、`bh_owned` 等——旧文档里的 `-M enum_avproducts` 在新版 `nxc` 里应改成 `-M enum_av`。
`nxc smb <TARGET_IP> -u <USER> -p <PASS> -M spider_plus -o OUTPUT_FOLDER=/tmp/spider`
条件：需要运行模块并传模块选项时使用（示例为 spider_plus 指定输出目录）。
作用：`-M` 选模块，`-o KEY=VALUE` 传模块选项。

## 预期输出与失败分支

- `crackmapexec` 满屏 `SyntaxWarning`：不是目标错误，是旧代码在 Python 3.12+ 上的语法告警；换 `nxc` 即消失。
- `nxc: error: argument protocol: invalid choice`：协议子命令限定 `{vnc,wmi,nfs,ssh,ldap,winrm,rdp,smb,mssql,ftp}`，旧教程里的写法需先确认本版是否支持。
- 模块不存在（`Module not found`）：旧名与新名不同（见上），用 `nxc <proto> -L` 查当前模块名。
- `-u`/`-p` 写成 `--user`/`--pass`：`nxc` 只认 `-u/-p` 与位置参数，长选项不存在。

## 对应检测观测

- 与 crackmapexec 相同：445/SMB 握手、NTLM 认证失败（4625）、LDAP 查询（4662）、WinRM 5985 登录（4624 类型 3）。
- 模块动作各有特征：`lsassy`/`handlekatz` 读 LSASS（Sysmon 10/进程访问），`spider_plus` 大量文件遍历，`zerologon`/`nopac` 大量 Netlogon/Kerberos 请求。

## 来源与许可

- 项目自行补写（MIT）。依据 `nxc 1.5.x`、`crackmapexec` 帮助与模块列表；工具许可按各自上游仓库。
