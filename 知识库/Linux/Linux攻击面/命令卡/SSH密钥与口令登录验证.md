# SSH 密钥与口令登录验证（R-LNX-01）

- 服务：SSH
- 端口：22/tcp（自定义端口用 `<PORT>`）
- 动作：验证密钥、口令与受限密钥登录，并区分失败原因
- 工具：`ssh`、`sshpass`
- 适用系统与版本：OpenSSH 客户端与服务端 9.x–10.x；靶场实测 OpenSSH 10.6p1
- 前提：已获得待测账号与凭据；仅在授权范围执行
- 占位符：`<TARGET_IP>`、`<PORT>`、`<USER>`、`<PASS>`、`<KEY_FILE>`、`<WRONG_KEY_FILE>`、`<RESTRICTED_KEY_FILE>`
- 证据状态：靶场实测

## 密钥认证

```bash
ssh -i <KEY_FILE> -p <PORT> -o IdentitiesOnly=yes <USER>@<TARGET_IP> id
```
条件：持有目标账号的私钥时使用；私钥需为当前用户可读且权限不过宽。
作用：-i 指定私钥文件，-p 指定 SSH 端口，-o IdentitiesOnly=yes 只尝试该私钥，末尾 `id` 是登录后执行的远端命令。

```bash
ssh -i <KEY_FILE> -p <PORT> -o PreferredAuthentications=publickey -o BatchMode=yes <USER>@<TARGET_IP> id
```
条件：需要非交互测试密钥是否被接受、避免回退到口令或键盘交互时使用。
作用：PreferredAuthentications=publickey 把候选认证方法限制为公钥，BatchMode=yes 禁止交互提示。

```bash
ssh -i <WRONG_KEY_FILE> -p <PORT> -o IdentitiesOnly=yes <USER>@<TARGET_IP> id
```
条件：验证错误私钥是否被拒绝、确认不是其他密钥或代理身份命中时使用。
作用：-i 指定不属于目标账号的私钥，IdentitiesOnly=yes 防止客户端尝试其他身份。

## 口令认证

```bash
sshpass -p '<PASS>' ssh -o PubkeyAuthentication=no -p <PORT> <USER>@<TARGET_IP> id
```
条件：目标允许口令认证且已获得测试账号口令时使用；验证前确认审计与授权。
作用：sshpass -p 以非交互方式提供口令，ssh 的 PubkeyAuthentication=no 关闭公钥尝试以只测口令分支。

```bash
sshpass -p '<WRONG_PASS>' ssh -o PubkeyAuthentication=no -p <PORT> <USER>@<TARGET_IP> id
```
条件：用于确认错误口令的失败回显与是否触发锁定/限速。
作用：与上一条相同但传入错误口令，仅验证失败分支。

## 受限密钥与可用认证方法

```bash
ssh -i <RESTRICTED_KEY_FILE> -p <PORT> <USER>@<TARGET_IP> id
```
条件：authorized_keys 条目带有 `command=`、`no-pty`、`no-port-forwarding` 等限制项时使用。
作用：-i 指定受限私钥，-p 指定端口，远端命令 `id` 会被 force command 替换。

```bash
ssh -tt -i <RESTRICTED_KEY_FILE> -p <PORT> <USER>@<TARGET_IP> id
```
条件：验证受限密钥是否禁止伪终端分配时使用。
作用：-tt 强制申请伪终端，用来触发 `no-pty` 限制的回显。

```bash
ssh -o PreferredAuthentications=none -p <PORT> <USER>@<TARGET_IP>
```
条件：不提交凭据，仅观察服务端允许的认证方法列表时使用。
作用：PreferredAuthentications=none 让客户端不提供任何认证方法，服务端失败信息会列出可接受方法。

## 预期输出与失败分支

- 认证成功：输出 `uid=<UID>(<USER>) gid=...`，`rc=0`。
- 密钥被拒：`<USER>@<TARGET_IP>: Permission denied (publickey,password,keyboard-interactive).`，`rc=255`。
- 口令错误：`Permission denied, please try again.`；sshpass 返回非零。
- 受限密钥：输出 force command 的结果（如 `restricted-ok`）；强制 `-tt` 时 `PTY allocation request failed on channel 0`，`rc=255`。
- authorized_keys 权限过宽：登录被拒，sshd 日志出现 `Authentication refused: bad ownership or modes for file .../.ssh/authorized_keys`；修正为 `600` 后恢复。

## 对应检测观测

- sshd 的 `Accepted publickey`、`Accepted password`、`Failed password`、`Postponed publickey`、`Connection closed by authenticating user` 日志。
- 同一来源对多账号的失败尝试、短时间内的口令尝试与 TTY 拒绝事件，见 [口令攻击与凭据复用检测映射](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/检测映射.md)。
- 受限密钥产生的强制命令会话与 authorized_keys 修改痕迹，见 [Linux 持久化检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 OpenSSH 10.6p1 靶场实测及 `man ssh`、`man sshd_config`、`man sshpass`。
