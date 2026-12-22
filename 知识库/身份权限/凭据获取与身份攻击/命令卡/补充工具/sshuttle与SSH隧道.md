# sshuttle 与 SSH 隧道（R-TOOL-10）

- 适用系统与版本：Linux；实测 OpenSSH 10.6p1、sshuttle 2.0.0（Kali Rolling 2026.3，WSL2）。
- 前提：`ssh` 隧道只需 ssh 登录权限；`sshuttle` 使用 iptables NAT REDIRECT，**需要 root**。本机非 root 下 `sudo -n` 报 `sudo: a password is required`（`run6.txt` 45 行附近），root 下可用（`run11.txt`）。
- 占位符：`<USER>`、`<SSH_HOST>`、`<PORT>`、`<KEY>`、`<LOCAL_PORT>`、`<TARGET_PORT>`、`<CIDR>`。
- 证据状态：靶场实测（`run6.txt`、`run6b.txt`、`run10.txt`、`run11.txt`）。

## SSH 端口转发

```bash
# 本地转发 -L：访问本地端口即转到远端目标
ssh -i <KEY> -p <PORT> -N -f -L <LOCAL_PORT>:127.0.0.1:<TARGET_PORT> <USER>@<SSH_HOST>
# 远程转发 -R：在远端开监听，转发回本地
ssh -i <KEY> -p <PORT> -N -f -R <LOCAL_PORT>:127.0.0.1:<TARGET_PORT> <USER>@<SSH_HOST>
# 动态转发 -D：SOCKS5 代理，配合 proxychains/chisel
ssh -i <KEY> -p <PORT> -N -f -D <LOCAL_PORT> <USER>@<SSH_HOST>
```

实测（`run6.txt` 20–33 行）：`ssh_L_http=200`、`ssh_R_http=200`、`ssh_D_socks=200`；`ss -lntp` 显示 ssh 同时监听 `127.0.0.1:<PORT>` 与 `[::1]:<PORT>`。

## sshuttle

```bash
# 把指定网段经 SSH 隧道转发；-N 不走 sshrc，-r 指定 ssh 目标；需 root 才能装 iptables 规则
sudo sshuttle -r <USER>@<SSH_HOST>:<PORT> <CIDR>
```

实测（`run11.txt` 8–30 行）：日志 `Starting sshuttle proxy (version 2.0.0)`、`fw: ready method name nat.`、`Method: nat`、`IPv4: on IPv6: on UDP: off DNS: off`、`iptables -w -t nat -A sshuttle-12300 -j REDIRECT --dest 127.0.0.1/32 -p tcp --to-ports 12300`，隧道期间 curl 得 200，退出时 `undoing changes.` 自动清规则。UDP/DNS 默认关闭，需要时另加参数并先确认目标支持。

## 失败输出与下一分支

- `ssh: connect to host ... port ...: Connection refused`：确认 sshd 端口与可达性，`nc -vz`。
- `sshuttle` 无输出且立刻退出：多半缺 root 权限；用 `sudo -n true` 或显式 `sudo` 输入口令测试。TUN 需求场景用 [ligolo-ng.md](ligolo-ng.md)。
- 私钥权限过宽被拒：`chmod 600 <KEY>`。

## 对应检测观测

- sshd 侧 `Accepted publickey/password`、连接复用长会话；转发流量在目标网段出现新来源（进入 SSH 主机所在位置）。

## 来源与许可

- OpenSSH 10.6p1（OpenBSD，BSD 许可）；sshuttle 2.0.0（apenwarr），LGPL-2.1；原始输出 `work/redteam/lab-20261230/raw/run6*.txt`、`run11.txt`。
