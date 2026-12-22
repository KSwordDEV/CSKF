# Linux 本地凭据（R-CRD-05）

- 适用系统与版本：Kali GNU/Linux Rolling 2026.3（WSL2，内核 6.18.33.2-microsoft-standard-WSL2）。
- 前提：授权范围内。读取 `/etc/shadow` 需要 root 或 shadow 组成员；SSH 私钥在用户主目录，读需要目标用户或 root。本批在本地 Kali 上以 root 查看，未读取或复制任何真实私钥。
- 占位符：`<USER>`。
- 证据状态：靶场实测（`work/redteam/lab-20261234/raw/run_k2.txt`、`run_k1.txt`、`run_k3.txt`）。

## 权限与 shadow 文件

```bash
# 属主与权限：root:shadow 640，且当前是否为 root / shadow 组
ls -l /etc/shadow /etc/gshadow
id
# 仅看用户名和哈希前缀，不把完整哈希写入报告
awk -F: '{print $1":"$2}' /etc/shadow | cut -d: -f1,2 | head -20
```

实测（`run_k2.txt:1-6`、`run_k3.txt:10-20`）：root 身份下 `/etc/shadow` 2094 字节、`root:shadow`，`/etc/gshadow` 1471 字节；`root:*`（锁定，无可用哈希，`root_hash_prefix=*`）。组成员：`sudo:x:27:WangWei-CM`、`adm:x:4:WangWei-CM`、`shadow:x:42:freerad,freerad-wpe`、`docker:x:114:`（Kali 默认安装下普通用户不在 shadow 组）。

## 可登录账户

```bash
# 有 shell 的账户（x 表示密码在 /etc/shadow）
awk -F: '$7 ~ /(bash|sh|zsh|fish)$/ {print $1" "$3" "$7}' /etc/passwd
```

实测（`run_k2.txt:75-81`）：`root`、`WangWei-CM`（1000）、`arpwatch`（984）、`cntlm`（976）、`postgres`（117）、`labuser`（1003）；注意 `labuser` 是本地实验账户。

## SSH 目录与私钥搜索

```bash
ls -la /root/.ssh /home/<USER>/.ssh
# 只找常见私钥文件名，避免把证书当成私钥
find / -xdev \( -name 'id_rsa' -o -name 'id_ed25519' -o -name '*.pem' \) 2>/dev/null | head -20
```

实测（`run_k2.txt:7-25`、`run_k1.txt:110-118`）：`/root/.ssh` 为空；`/home/WangWei-CM/.ssh` 有 `agent/` 子目录与 `known_hosts`（978 字节）、`known_hosts.old`（142 字节），无 `id_rsa`/`id_ed25519`。`find` 命中的 `*.pem` 全是 `/etc/ssl/certs/` 与 `/etc/testssl/` 的 CA 证书，不是私钥。

## 相关包与工具

```bash
# impacket 的 python 包存在但脚本入口未装，校验命令时要看实际脚本路径
python3 -c "import impacket; print(impacket.__file__)" 2>&1
command -v secretsdump.py || echo "secretsdump.py MISSING"
```

实测（`run_k2.txt:177-189`）：`impacket` 无 `__version__` 属性（取版本会报 `AttributeError`），`dpkg` 显示 `impacket-scripts`、`python3-impacket`、`python3-kerberos`、`python3-minikerberos` 已装，但 PATH 中 `secretsdump.py` 为 MISSING。Windows 侧的 SAM/LSA 解析见 [SAM与LSA.md](SAM与LSA.md)。

## 失败输出与下一分支

- 非 root 读 `/etc/shadow`：`Permission denied`；先看自己是否在 `shadow`/`adm` 组，再考虑 [Linux权限枚举.md](../提权命令卡/Linux权限枚举.md) 的 sudo/SUID 路径。
- `find` 命中大量 `*.pem`：逐一看是否 `BEGIN PRIVATE KEY`，CA 证书不算凭据；不要把它们打包带走。
- 没有 `id_rsa`：检查 `~/.ssh/authorized_keys` 与 agent socket（`SSH_AUTH_SOCK`），本批未见 authorized_keys。
- 本机 `/etc/shadow` 的 root 是 `*` 锁定：不能直接做离线破解演示；需要真实哈希请用隔离靶场单独造账户。

## 对应检测观测

- 非授权进程读取 `/etc/shadow` 或 `.ssh` 目录（audit `-w /etc/shadow -p r` / 6256；本 WSL 无 auditd）。
- `sudo` 使用记录在 `/var/log/auth.log`（`run_k3.txt:95-100` 有 sudo 会话打开/关闭记录）。
- `/home/<USER>/.ssh` 文件列表变化可作为持久化线索（authorized_keys 新增）。

## 相关

- 机制正文：[文件与历史记录凭据搜索-T1552.md](../../文件与历史记录凭据搜索-T1552.md)
- 同一批次：[Kerberos票据文件.md](Kerberos票据文件.md)、[Linux权限枚举.md](../提权命令卡/Linux权限枚举.md)
- 系统命令：[Linux/操作命令卡](../../../../Linux/操作命令卡/README.md)

## 来源与许可

- Kali Rolling 2026.3 自带工具（`awk`、`find`、`ls`、`klist`）；impacket 包；项目自行补写。
- 原始输出在 `work/redteam/lab-20261234/raw/run_k1.txt`、`run_k2.txt`、`run_k3.txt`（本地，被 `.gitignore` 忽略）。
