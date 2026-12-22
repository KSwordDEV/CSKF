# SSH 代理转发检查（R-LNX-01）

- 服务：SSH ｜ 端口：22/tcp（自定义端口用 `<PORT>`） ｜ 动作：检查 ssh-agent 身份共享与 `-A` 代理转发行为 ｜ 工具：`ssh-agent`、`ssh-add`、`ssh` ｜ 适用系统与版本：OpenSSH 客户端与服务端 9.x–10.x（核对版本 10.6p1） ｜ 前提：已持有可登录目标账号的私钥；仅在授权主机之间测试 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<KEY_FILE>` ｜ 证据状态：靶场实测

## 启动代理并加载身份

`eval "$(ssh-agent -s)"`
条件：当前会话需要集中管理私钥、避免每次登录都输入口令时使用。
作用：ssh-agent -s 输出 shell 变量赋值，eval 将其在当前 shell 生效（设置 `SSH_AUTH_SOCK` 与 `SSH_AGENT_PID`）。
`ssh-add <KEY_FILE>`
条件：私钥已加密或需要在多个会话复用身份时使用。
作用：ssh-add 把指定私钥加载到当前 ssh-agent。
`ssh-add -l`
条件：验证代理中已加载的身份指纹时使用。
作用：-l 列出代理中的公钥指纹，不暴露私钥内容；无身份时输出 `The agent has no identities.` 且 `rc=1`。

## 转发验证

`ssh -A -p <PORT> -i <KEY_FILE> <USER>@<TARGET_IP> 'ssh-add -l'`
条件：测试目标是否允许代理转发并能在远端使用本地身份时使用；需服务端 `AllowAgentForwarding yes`。
作用：-A 开启代理转发，-p 指定端口，-i 指定登录私钥，远端 `ssh-add -l` 查看转发过来的身份列表。
`ssh -p <PORT> -i <KEY_FILE> <USER>@<TARGET_IP> 'ssh-add -l'`
条件：作为上一条的对照，确认未开启 -A 时远端没有可用代理时使用。
作用：去掉 -A，其余参数相同，用于比较远端 `SSH_AUTH_SOCK` 是否存在。
`ssh-add -D`
条件：测试结束清理代理中的全部身份时使用。
作用：-D 删除当前 ssh-agent 中的全部身份。

## 预期输出与失败分支

- 加载成功：`Identity added: <KEY_FILE> (...)`；`ssh-add -l` 输出 `<位数> SHA256:<指纹> ... (ED25519)`。
- 带 `-A`：远端输出 `SSH_AUTH_SOCK=<socket 路径>` 与同样的 `ssh-add -l` 指纹，`rc=0`。
- 不带 `-A`：远端输出 `SSH_AUTH_SOCK=empty` 与 `Could not open a connection to your authentication agent.`。
- 服务端禁止转发：连接仍可成功，但远端没有代理 socket；检查 `sshd_config` 的 `AllowAgentForwarding`。

## 对应检测观测

- sshd 会话日志与远端临时 agent socket 路径（`/tmp/ssh-*/agent.*`）。
- 跨主机连续登录中复用同一公钥指纹的模式，见 [口令攻击与凭据复用检测映射](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/检测映射.md)。
- 非预期主机的代理转发连接，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 OpenSSH 10.6p1 隔离靶场实测及 `man ssh`、`man ssh-agent`、`man ssh-add`。
