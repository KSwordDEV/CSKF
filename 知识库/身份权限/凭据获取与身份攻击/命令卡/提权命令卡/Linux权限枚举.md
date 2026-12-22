# Linux 权限枚举（R-CRD-06）

- 适用系统与版本：Kali GNU/Linux Rolling 2026.3（WSL2，内核 6.18.33.2-microsoft-standard-WSL2）。
- 前提：授权范围内；`sudo -l`、SUID/能力枚举是本地检查命令，不执行任何提权利用。本批以 root 身份查看，root 视角的 sudo 结果与普通用户不同。
- 占位符：`<USER>`。
- 证据状态：靶场实测（`work/redteam/lab-20261234/raw/run_k2.txt`、`run_k3.txt`）。

## sudo 规则

```bash
sudo -n -l 2>&1
ls -l /etc/sudoers /etc/sudoers.d
grep -rv '^#' /etc/sudoers.d 2>/dev/null
```

实测（`run_k2.txt:26-34,82-93`）：root 身份下 `sudo -l` 为 `(ALL : ALL) ALL`；`/etc/sudoers.d/` 有两个文件：`kali-grant-root`（`%kali-trusted ALL=(ALL:ALL) NOPASSWD: ALL`）与 `ospd-openvas`（`_gvm ALL = NOPASSWD: /usr/sbin/openvas`）。`/etc/sudoers` 本身 `-r--r----- root:root`。普通用户 `WangWei-CM` 在 `sudo` 组（`run_k3.txt:12`），但其 sudo 需要密码（`sudo` 行为见前几批的密码提示）。

## SUID 与 SGID

```bash
find / -xdev -perm -4000 -type f 2>/dev/null | sort
find / -xdev -perm -2000 -type f 2>/dev/null | sort
```

实测（`run_k2.txt:35-72`）：SUID 共 34 个，包括 `chfn`、`chsh`、`fusermount3`、`gpasswd`、11 个 `kismet_cap_*`（第 41-51 行）、`ksu.mit`、`mount`、`ntfs-3g`、`passwd`、`pkexec`、`rsh-redone-rlogin/rsh`、`su`、`sudo`、`umount`、`dbus-daemon-launch-helper`、`auth_pam_tool`、`chrome-sandbox`、`ssh-keysign`、`Xorg.wrap`、`exim4`、`mount.cifs`、`mount.nfs`、`pppd`；SGID 10 个（第 72 行）。判定要点：`kismet_cap_*`、`rsh-redone-*`、`ksu.mit` 是 Kali 自带实验工具，不等于可直接利用；`mount`/`umount`/`pkexec` 是否可提权取决于版本与是否允许调用，要逐个核对版本。

## 文件能力（getcap）

```bash
getcap -r / 2>/dev/null
```

实测（`run_k3.txt:2-9`）：`getcap_usrcount=4`：
- `/usr/bin/fping cap_net_raw=ep`
- `/usr/bin/dumpcap cap_net_admin,cap_net_raw=eip`
- `/usr/lib/x86_64-linux-gnu/gstreamer1.0/gstreamer-1.0/gst-ptp-helper cap_net_bind_service,cap_net_admin,cap_sys_nice=ep`
- `/usr/lib/nmap/nmap cap_net_bind_service,cap_net_admin,cap_net_raw=eip`

这些是抓包/网络工具需要的能力，没有 `cap_setuid`/`cap_setgid`/`cap_dac_read_search` 这类高风险组合。

## 全盘可写路径的误报

```bash
# 世界可写文件/链接：多半是 systemd 的 wants 链接或 tmp 目录
find / -xdev -perm -0002 \( -type f -o -type l \) 2>/dev/null | head -50
```

实测（`run_k3.txt:21-32`）：`world_writable_count=181`，示例是 `/etc/systemd/system/*.wants/*.socket`、`systemd-networkd.service`（链接目标）、`getty@tty1.service` 等链接，不能据此判「任意文件覆盖提权」，要逐个 `ls -l` 看是不是链接与先后权限。

## 失败输出与下一分支

- `sudo -l` 提示要密码：非交互脚本里加 `-n`，记「需要密码」而不是「无权限」；本批 root 下执行看不到普通用户的规则，需普通用户身份复核（见 `run_k2.txt:26-34`）。
- 普通用户下 `find /` 有大量 Permission denied：用 `-xdev` 防止跨挂载扫到 WSL 的 `/mnt/*`。
- 找到 SUID 后不要直接跑利用：先 `--version` 核对版本、查对应补丁状态，再决定是否实验。
- 提权路线还看 [systemd与PAM.md](systemd与PAM.md) 与 [Linux内核与容器.md](Linux内核与容器.md)。

## 对应检测观测

- 批量 `find / -perm -4000` 与 `getcap -r /` 会产生大量文件遍历，fanotify/audit 可观测（本 WSL 无 auditd）。
- `sudo` 规则读写 `/etc/sudoers*`，需 root；`/var/log/auth.log` 有 sudo 命令记录（`run_k3.txt:95-100`）。

## 相关

- 同一批次：[Linux本地凭据.md](../凭据命令卡/Linux本地凭据.md)、[systemd与PAM.md](systemd与PAM.md)
- 系统命令：[Linux/操作命令卡](../../../../Linux/操作命令卡/README.md)

## 来源与许可

- `find`、`getcap`（libcap）、`sudo`（Kali 预装）；项目自行补写。
- 原始输出在 `work/redteam/lab-20261234/raw/run_k2.txt`、`run_k3.txt`（本地，被 `.gitignore` 忽略）。
