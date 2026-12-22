# Linux 本地凭据（R-CRD-05）

- 服务：Linux 本地账户与凭据文件（`/etc/shadow`、`/home/*/.ssh`） ｜ 端口：— ｜ 动作：检查 shadow 权限、枚举可登录账户与 SSH 目录/私钥、确认 impacket 脚本可用性 ｜ 工具：`ls`、`id`、`awk`、`find`、`python3`、`command -v` ｜ 适用系统与版本：Kali Rolling（内核 6.x）及其他 Debian 系 Linux ｜ 前提：授权范围内；读取 `/etc/shadow` 需要 root 或 `shadow` 组成员；SSH 私钥位于用户主目录，读取需要目标用户或 root；只读检查，不复制真实私钥 ｜ 占位符：`<USER>` ｜ 证据状态：靶场实测

## 权限与 shadow 文件

`ls -l /etc/shadow /etc/gshadow`
条件：查看 shadow 文件的属主与权限位，判断当前身份能否读取时使用。
作用：输出权限与属主；Debian 系默认 `root:shadow 640`，只有 root 与 `shadow` 组可读。
`id`
条件：确认当前 uid 及是否属于 `shadow`、`adm`、`sudo` 组时使用。
作用：列出 uid、gid 与附加组；非 root 且不在 `shadow` 组时，后续读 `/etc/shadow` 会 `Permission denied`，应先判断能否读再决定是否走提权枚举。
`awk -F: '{print $1":"$2}' /etc/shadow | cut -d: -f1,2 | head -20`
条件：已有读取权限、需要确认哪些账户存在可用口令哈希时使用；报告中只引用哈希前缀。
作用：`-F:` 以冒号分列，打印用户名与 hash 字段；`cut -d: -f1,2` 再取前两列，`head -20` 只取前 20 行。`*`、`!`、`!!` 表示无可用口令哈希（锁定或未设口令）；`$y$`、`$6$`、`$5$` 等是算法前缀。完整哈希是凭据材料，报告只记录前缀，不保存完整值。

## 可登录账户

`awk -F: '$7 ~ /(bash|sh|zsh|fish)$/ {print $1" "$3" "$7}' /etc/passwd`
条件：枚举具有可交互 shell 的账户及其 UID、shell 路径时使用。
作用：`-F:` 分列，`$7` 为登录 shell，正则匹配常见 shell；输出「用户名 UID shell」。`/etc/passwd` 第二列 `x` 表示口令哈希在 `/etc/shadow`；服务账户即使有 shell 也应看是否锁定。

## SSH 目录与私钥搜索

`ls -la /root/.ssh /home/<USER>/.ssh`
条件：查看 root 与目标用户 `.ssh` 目录内容时使用；需要相应读权限。
作用：`-la` 显示隐藏项与时间；常见 `authorized_keys`、`known_hosts`、`known_hosts.old`、`agent/` 子目录，出现 `id_rsa`、`id_ed25519` 等才是私钥文件。
`find / -xdev \( -name 'id_rsa' -o -name 'id_ed25519' -o -name '*.pem' \) 2>/dev/null | head -20`
条件：全盘按常见私钥文件名搜索时使用；`-xdev` 不跨文件系统。
作用：`-xdev` 限于根文件系统避免扫到挂载盘，`2>/dev/null` 抑制权限错误，`head -20` 只看前 20 条。命中的 `*.pem` 多数是 `/etc/ssl/certs` 等处的 CA 证书，要逐个看是否含 `BEGIN PRIVATE KEY` 才判定为私钥。

## 相关包与工具

`python3 -c "import impacket; print(impacket.__file__)" 2>&1`
条件：确认 impacket 模块能否导入及其安装路径时使用；不发起网络连接。
作用：打印模块文件路径；impacket 无 `__version__` 属性，按版本取属性会 `AttributeError`，这不能说明未安装。版本用包管理器查询。
`command -v secretsdump.py || echo "secretsdump.py MISSING"`
条件：确认 impacket 脚本入口是否在 PATH 中时使用。
作用：存在则打印路径，否则输出 `secretsdump.py MISSING`；`python3-impacket` 已装但脚本入口可能未进 PATH，可改用模块方式或全路径调用。

## 预期输出与失败分支

- 非 root 读 `/etc/shadow`：`Permission denied`。先确认是否在 `shadow`/`adm` 组，再看 [Linux权限枚举.md](../提权命令卡/Linux权限枚举.md) 的 sudo/SUID 路径。
- shadow 中 root 字段为 `*`：属于锁定/无可用哈希，不能直接做离线破解演示；需要可破解哈希时在隔离靶场另建测试账户。
- `.ssh` 下没有 `id_rsa`/`id_ed25519`：检查 `authorized_keys` 与 `SSH_AUTH_SOCK`（agent 转发）；本卡只读检查，不搬运私钥。
- `find` 命中大量 `*.pem`：多是 CA 证书，逐个确认 `BEGIN PRIVATE KEY`，CA 证书不算凭据，不要打包带走。
- `impacket` 缺 `__version__`、`secretsdump.py` 不在 PATH：属打包方式差异，用 `python3 -m` 或包管理器确认已安装版本；Windows 侧的 SAM/LSA 解析见 [SAM与LSA.md](SAM与LSA.md)。

## 对应检测观测

- 非授权进程读取 `/etc/shadow` 或 `.ssh` 目录（audit `-w /etc/shadow -p r` 规则；需 audit 子系统支持）。
- `sudo` 使用记录在 `/var/log/auth.log`。
- `/home/<USER>/.ssh/authorized_keys` 新增条目可作为持久化线索。

## 相关

- 机制正文：[文件与历史记录凭据搜索-T1552.md](../../文件与历史记录凭据搜索-T1552.md)
- 同一批次：[Kerberos票据文件.md](Kerberos票据文件.md)、[Linux权限枚举.md](../提权命令卡/Linux权限枚举.md)
- 系统命令：[Linux/操作命令卡](../../../../Linux/操作命令卡/README.md)

## 来源与许可

- Kali Rolling 预装的 `awk`、`find`、`ls`、`id`、`python3`；impacket（上游开源许可）；项目自行补写，MIT 许可。
- 卡片只保留可迁移命令与判读，不保存真实哈希或私钥。
