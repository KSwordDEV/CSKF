# 账户、权限与 ACL（R-LDIAG-11）

- 适用系统与版本：Linux；实测 glibc getent、acl（getfacl/setfacl）、libcap（getcap/setcap）、visudo（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：列账户普通用户可读；修改 ACL/capabilities 与 sudoers 需要 root。
- 占位符：`<USER>`、`<FILE>`、`<PATH>`、`<SUDO_FILE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261225/raw/run7.txt` 第 45–97 行、`raw/run9.txt` 第 23–26 行、`raw/run11.txt` 第 21–26 行）；机制参照 [文件权限](../文件权限/README.md)、[权限边界](../权限边界/README.md)。

## 账户与组

```bash
# getent 走 NSS（本地文件 + 可能 LDAP），比直接读 /etc/passwd 更接近实际鉴权来源
getent passwd | head -5
getent passwd <UID>
getent group sudo
# 当前用户身份、补充组与文件创建掩码
id
umask
```

实测：

```text
root:x:0:0:root:/root:/bin/bash
daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin
WangWei-CM:x:1000:1000::/home/WangWei-CM:/bin/bash
sudo:x:27:WangWei-CM
uid=1000(WangWei-CM) gid=1000(WangWei-CM) groups=1000(WangWei-CM),4(adm),24(cdrom),27(sudo),...
0022
```

## ACL 查看与设置

```bash
# -m 增加/修改条目；-x 删除某条目；-p 保留前导斜杠（getfacl 默认打印 # file:）
setfacl -m u:nobody:rw <FILE>
getfacl <FILE>
# 目录默认 ACL：d: 前缀，新建文件和子目录继承
setfacl -m d:u:nobody:rx <DIR>
getfacl <DIR>
setfacl -x u:nobody <FILE>
```

实测 `getfacl` 输出（含 mask）：

```text
# file: acl_dir/f1
# owner: WangWei-CM
# group: WangWei-CM
user::rw-
user:nobody:rw-
group::r--
mask::rw-
other::r--
```

`setfacl -x u:nobody` 后 `getfacl -p ... | grep -c nobody` 为 0。

## 文件能力 capabilities

```bash
# getcap 看文件 capability；-r 递归查某目录（重点 /usr/bin、/usr/sbin）
getcap <FILE>
getcap -r /usr/bin 2>/dev/null | head -10
# setcap 赋权（需 CAP_SETFCAP/root）；-r 移除
setcap cap_net_raw+ep <FILE>
setcap -r <FILE>
# 进程自身能力位图在 /proc/self/status（见进程状态）
grep Cap /proc/self/status
```

实测（非 root）：`setcap cap_net_raw+ep ./cap_test` 报 `unable to set CAP_SETFCAP effective capability: Operation not permitted`；以 root 执行 `setcap_rc=0`，`getcap ./cap_root_test` 输出 `./cap_root_test cap_net_raw=ep`。系统已有：`/usr/bin/fping cap_net_raw=ep`、`/usr/bin/dumpcap cap_net_admin,cap_net_raw=eip`。

## sudoers 语法检查

```bash
# -c 校验全部 sudoers 与 sudoers.d；-f 校验指定文件（语法错误会打印行号与原因）
visudo -c
visudo -cf <SUDO_FILE>
ls -la /etc/sudoers.d/
```

实测（root）：`/etc/sudoers: parsed OK`、`/etc/sudoers.d/kali-grant-root: parsed OK`、`/etc/sudoers.d/ospd-openvas: parsed OK`，`rc=0`。非 root 执行报 `visudo: unable to open /etc/sudoers: Permission denied`。

## 失败输出与下一分支

- `setfacl: Operation not permitted`：文件系统未挂 `acl` 选项或非属主；`findmnt -T <FILE>` 查选项。
- `getcap` 无输出：该文件没有文件 capability；不要当命令失败（返回码 0）。
- `visudo: syntax error in ...`：先修语法再 `sudo`，否则编辑的坏文件会让所有 sudo 不可用；保留一份当前可用的备份内容。
- `getent` 找不到用户但 `/etc/passwd` 有：NSS 配置（`/etc/nsswitch.conf`）或容器里用户未同步。
- 无法判断权限为什么放行：按 [权限边界](../权限边界/README.md) 的“用户-组-能力-ACL”顺序核对 `id` + `getfacl` + `getcap`。

## 对应检测观测

- 提权线索：新增的 SUID/CAP 可执行文件（`find / -perm -4000` 前后对比、`getcap -r /`）、`/etc/sudoers.d/` 新文件、`sudo` 免密条目。与 [Linux提权](../Linux与内核攻防/Linux提权/README.md) 与 [权限配置](../权限配置/README.md) 对照。
- 修改 `/etc/passwd`、`/etc/sudoers` 是 auditd 重点监视对象（见 [auditd.md](auditd.md)）。

## 来源与许可

- 命令来自 glibc getent、acl、libcap、sudo visudo 实测与各自 man 页。
- 靶场配置与原始输出在 `work/redteam/lab-20261225/`（本地，被 `.gitignore` 忽略）。
