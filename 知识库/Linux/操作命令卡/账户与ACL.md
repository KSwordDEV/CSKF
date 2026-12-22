# 账户、权限与 ACL（R-LDIAG-11）

- 服务：Linux 账户、ACL、文件 capability 与 sudoers 配置 ｜ 端口：— ｜ 动作：查询账户与组、查看/设置 ACL 与文件 capability、检查 sudoers 语法 ｜ 工具：`getent`、`id`、`umask`、`getfacl`、`setfacl`、`getcap`、`setcap`、`visudo`、`grep` ｜ 适用系统与版本：Linux glibc getent、acl（getfacl/setfacl）、libcap（getcap/setcap）、sudo visudo ｜ 前提：查询账户、查看 ACL/能力普通用户可读；设置 ACL/capability、读取 `/etc/sudoers` 与校验 sudoers 需 root 或属主权限 ｜ 占位符：`<USER>`、`<UID>`、`<GID>`、`<FILE>`、`<DIR>`、`<SUDO_FILE>` ｜ 证据状态：靶场实测

## 账户与组

`getent passwd | head -5`
条件：确认 NSS 返回的账户条目格式时使用。
作用：getent 走 NSS（本地文件，可能含 LDAP/SSSD），比直接读 `/etc/passwd` 更接近实际鉴权来源；输出 `用户名:x:UID:GID:注释:家目录:shell`。
`getent passwd <UID>`
条件：按 UID 或用户名反查账户条目时使用。
作用：参数可为数字 UID 或用户名，返回对应 passwd 条目；查不到时无输出且返回码非 0。
`getent group sudo`
条件：确认哪些用户属于可提权/管理组时使用。
作用：输出 `sudo:x:GID:成员列表`；成员列表为空表示仅 root 可用。
`id`
条件：记录当前身份、主组与补充组时使用。
作用：输出 `uid=<UID>(<USER>) gid=<GID>(...) groups=...`。
`umask`
条件：确认新建文件/目录的默认权限掩码时使用。
作用：输出八进制掩码（常见 `0022`），新建文件权限为 666 与掩码取反后按位与。

## ACL 查看与设置

`setfacl -m u:nobody:rw <FILE>`
条件：需要给指定用户单独赋权而不改属主/属组时使用；需文件属主或 root，且文件系统挂载启用 `acl`。
作用：-m 修改/新增条目，`u:nobody:rw` 给 nobody 读写权限，内核自动生成或更新 mask。
`getfacl <FILE>`
条件：查看文件 ACL 与 mask 时使用。
作用：输出 `# file:`、`# owner:`、`# group:` 及 `user::`、`user:nobody:`、`group::`、`mask::`、`other::` 条目；有 mask 时具名用户/组的有效权限还要与 mask 取交集。
`setfacl -m d:u:nobody:rx <DIR>`
条件：需要让目录下新建文件/子目录默认继承 ACL 时使用。
作用：`d:` 前缀设置默认 ACL，只作用于后续新建对象，不改变已有文件。
`getfacl <DIR>`
条件：查看目录的访问 ACL 与默认 ACL 时使用。
作用：默认 ACL 以 `default:` 开头输出；默认格式会省略前导 `/`，可加 `-p` 保留。
`setfacl -x u:nobody <FILE>`
条件：需要移除指定用户的 ACL 条目时使用。
作用：-x 删除匹配条目；删除后 `getfacl <FILE>` 不再出现 nobody。

## 文件能力 capabilities

`getcap <FILE>`
条件：查看单个文件是否带 Linux file capability 时使用。
作用：有则输出 `<FILE> cap_net_raw=ep` 等，无则无输出且 `rc=0`。
`getcap -r /usr/bin 2>/dev/null | head -10`
条件：递归清点 `/usr/bin` 下带能力的可执行文件时使用。
作用：-r 递归目录，2>/dev/null 抑制权限报错；输出如 `cap_net_raw=ep`、`cap_net_admin,cap_net_raw=eip`。
`setcap cap_net_raw+ep <FILE>`
条件：需要给文件添加文件 capability 时使用；需 root 或 CAP_SETFCAP。
作用：`cap_net_raw+ep` 在 effective/permitted 集合设置 cap_net_raw；非 root 报 `unable to set CAP_SETFCAP effective capability: Operation not permitted`。
`setcap -r <FILE>`
条件：需要移除文件上的全部 capability 时使用。
作用：-r 清除全部 capability 条目，需 root。
`grep Cap /proc/self/status`
条件：查看当前进程的能力位图时使用。
作用：输出 `CapInh`、`CapPrm`、`CapEff`、`CapBnd`、`CapAmb` 十六进制位图（详见 [进程状态](../进程状态/README.md)）。

## sudoers 语法检查

`visudo -c`
条件：需要校验系统全部 sudoers 与 `/etc/sudoers.d` 语法时使用；读取 `/etc/sudoers` 通常需 root。
作用：-c 检查模式，逐文件输出 `... parsed OK`，`rc=0` 表示全部合法；语法错误会给出文件、行号与原因，且非 root 报 `visudo: unable to open /etc/sudoers: Permission denied`。
`visudo -cf <SUDO_FILE>`
条件：校验单个候选 sudoers 文件时使用。
作用：-f 指定文件路径，与 -c 联用只检查不编辑。
`ls -la /etc/sudoers.d/`
条件：巡检 sudoers drop-in 目录里新增或异常文件时使用。
作用：列出文件名、权限与属主；该目录只应包含包管理或管理员确认的规则文件。

## 预期输出与失败分支

- `setfacl: Operation not permitted`：文件系统未挂 `acl` 选项或当前用户非属主；用 `findmnt -T <FILE>` 查挂载选项。
- `getcap` 无输出：该文件没有文件 capability，不是命令失败（返回码 0）。
- `visudo: syntax error in ...`：先修语法再 `sudo`，坏文件会让所有 sudo 不可用；修改前保留一份当前可用内容。
- `getent` 找不到用户但 `/etc/passwd` 有：NSS 配置（`/etc/nsswitch.conf`）或容器里用户未同步。
- 无法判断权限为何放行：按 [权限边界](../权限边界/README.md) 的“用户-组-能力-ACL”顺序核对 `id` + `getfacl` + `getcap`。

## 对应检测观测

- 提权线索：新增的 SUID/CAP 可执行文件（`find / -perm -4000` 前后对比、`getcap -r /`）、`/etc/sudoers.d/` 新文件、`sudo` 免密条目。与 [Linux提权](../Linux与内核攻防/Linux提权/README.md) 与 [权限配置](../权限配置/README.md) 对照。
- 修改 `/etc/passwd`、`/etc/sudoers` 是 auditd 重点监视对象（见 [auditd.md](auditd.md)）。

## 来源与许可

- 命令来自 glibc getent、acl、libcap、sudo visudo 的 `man` 页及隔离靶场实测；各工具许可按上游；机制参照 [文件权限](../文件权限/README.md)、[权限边界](../权限边界/README.md)。
- 项目补写部分采用 MIT 许可。
