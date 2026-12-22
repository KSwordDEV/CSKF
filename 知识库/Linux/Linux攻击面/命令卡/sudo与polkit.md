# sudo、pkexec 与 polkit（R-LNX2-02）

服务：sudo / polkit ｜ 端口：— ｜ 动作：核对 sudo 规则、版本与失败分支，检查 pkexec/polkit 授权链 ｜ 工具：`sudo`、`visudo`、`pkaction`、`pkexec`、`script`、`journalctl` ｜ 适用系统与版本：sudo 1.9.x、polkit/pkexec 127；靶场实测 sudo 1.9.17p2、pkexec 127 ｜ 前提：在授权主机上以可触发提权的低权用户测试；新增规则仅供验证，结束后删除 ｜ 占位符：`<USER>`、`<CMD>`、`<POLICY_FILE>` ｜ 证据状态：靶场实测

## 版本与规则文件

`sudo -V | head -1; pkexec --version; pgrep -a polkitd`
条件：确认 sudo 与 pkexec/polkit 版本及守护进程是否运行时使用。
作用：分别打印版本行、pkexec 版本和 polkitd 命令行。
`grep -vE "^\s*(#|$)" /etc/sudoers; ls -l /etc/sudoers.d; cat /etc/sudoers.d/*`
条件：查看生效的 sudoers 规则与 drop-in 文件权限时使用。
作用：grep 去掉注释与空行，ls 展示权限，cat 输出 drop-in 内容。
`visudo -c`
条件：在改动 sudoers 前后校验语法时使用。
作用：-c 仅检查模式，每个文件打印 parsed OK。
`sudo -n -l`
条件：以目标用户列出可用 sudo 规则时使用。
作用：-n 不提示口令，-l 显示 Defaults 与可执行命令。
`sudo -n <CMD>`
条件：验证某条命令是否在免密规则内时使用。
作用：-n 无口令直接执行，-l 规则之外会返回需要密码。

## 口令失败分支

`printf 'wrongpass\n' | sudo -S <CMD>`
条件：在授权环境观察 sudo 口令失败回显时使用。
作用：-S 从标准输入读取口令，错误口令逐次重试后计数。
`printf '\n' | sudo -S <CMD>`
条件：确认空口令输入的处理时使用。
作用：-S 读取到空行，返回未提供口令的错误。
`grep -a sudo /var/log/auth.log | tail -5`
条件：核对 sudo 调用与失败是否写入认证日志时使用。
作用：-a 把日志当文本处理，tail 取最后几条。
`journalctl _COMM=sudo -n 10`
条件：从 journal 按进程名查看 sudo 记录时使用。
作用：_COMM 过滤进程名，-n 限制条数。

## pkexec 与 polkit

`pkaction --action-id org.freedesktop.policykit.exec --verbose`
条件：查看 pkexec 对应 polkit 动作的默认授权要求时使用。
作用：--action-id 指定动作，--verbose 输出 implicit any/inactive/active 三档。
`ls /usr/share/polkit-1/actions`
条件：清点系统安装的 polkit 动作定义时使用。
作用：列出各服务的 `.policy` 文件。
`pkexec <CMD>`
条件：在无控制终端环境验证 pkexec 行为时使用。
作用：pkexec 需要文本认证代理，无 tty 时直接报错。
`script -qec 'pkexec <CMD>' /dev/null`
条件：在伪终端中观察 pkexec 认证提示时使用。
作用：-q 静默 script 自身消息，-c 执行命令，-e 返回子命令退出码。
`journalctl _COMM=pkexec -n 10`
条件：核对 pkexec 调用是否进入日志时使用。
作用：_COMM 过滤 pkexec 进程。

## 预期输出与失败分支

- `/etc/sudoers` 中 `%sudo ALL=(ALL:ALL) ALL` 表示 sudo 组仍需口令；`NOPASSWD` 条目无需口令。
- `sudo -n -l` 命中规则时输出 `(<RUNAS>) NOPASSWD: <CMD>`，`rc=0`；未命中输出 `sudo: a password is required`，`rc=1`。
- 多次错误口令后输出 `sudo: 3 incorrect password attempts`，`rc=1`；空输入输出 `sudo: no password was provided`。
- 无 tty 执行 pkexec 输出 `Error creating textual authentication agent: Error opening current controlling terminal ... /dev/tty ...: No such device or address`，`rc=127`。
- 伪终端下 pkexec 提示 `Authentication is needed to run '<CMD>' as the super user`，需输入授权账户口令。

## 判读要点

- `/etc/sudoers` 里的 `@includedir /etc/sudoers.d` 会加载目录下文件，文件必须 root 所有且为 0440。
- sudo 失败原因区分「规则不匹配」（要口令）与「无权限/语法错误」，改动用 `visudo -c` 验证。
- pkexec 是 SUID 程序并委托 polkitd；动作默认 `auth_admin` 时非交互调用会失败。

## 对应检测观测

- sudo 会话成功/失败与口令尝试计数见 [口令攻击与凭据复用检测映射](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/检测映射.md)。
- 认证日志与 journald 过滤方式见 [痕迹与清理](痕迹与清理.md)。

## 相关

- 上级索引：[命令卡 README](README.md)；同批：[本地枚举](本地枚举.md)、[SUID与capabilities](SUID与capabilities.md)。

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离靶场中对应发行版工具实测与 `man` 页整理。
