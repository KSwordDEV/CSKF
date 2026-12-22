# SSH 主机密钥采集（R-LNX-01）

- 服务：SSH
- 端口：22/tcp（自定义端口用 `<PORT>`）
- 动作：采集目标 SSH 主机公钥与版本线索，并管理 known_hosts
- 工具：`ssh-keyscan`、`ssh-keygen`、`ssh`
- 适用系统与版本：OpenSSH 客户端与服务端 9.x–10.x；靶场实测 OpenSSH 10.6p1
- 前提：目标 SSH 端口可达；主机公钥采集不需要认证
- 占位符：`<TARGET_IP>`、`<PORT>`、`<HOST_KEY_FILE>`
- 证据状态：靶场实测

## 本机版本与服务端 banner

```bash
ssh -V
```
条件：开始采集前确认本地客户端版本，排查选项差异时使用。
作用：-V 打印 OpenSSH 客户端版本与 OpenSSL 版本后退出。

```bash
ssh-keyscan -p <PORT> <TARGET_IP> 2>&1 | tee <HOST_KEY_FILE>
```
条件：目标 SSH 端口开放且允许匿名收集主机公钥时使用；无需登录凭据。
作用：-p 指定目标端口，2>&1 把服务端 banner 注释合入输出，tee 同时写入 <HOST_KEY_FILE> 并显示。

```bash
ssh-keygen -lf <HOST_KEY_FILE>
```
条件：已取得主机公钥文件，用于核验公钥长度与指纹。
作用：-l 显示公钥指纹，-f 指定待查看的公钥文件。

```bash
ssh-keygen -F '[<TARGET_IP>]:<PORT>' -f <HOST_KEY_FILE>
```
条件：需要确认目标主机记录是否已在 known_hosts 中时使用。
作用：-F 按主机名查找记录，非默认端口要用方括号包住主机:端口，-f 指定 known_hosts 文件。

```bash
ssh-keygen -R '[<TARGET_IP>]:<PORT>' -f <HOST_KEY_FILE>
```
条件：目标主机密钥已变化或需要清理旧记录时使用；执行前确认对方主机可信。
作用：-R 从指定文件删除该主机记录，旧文件保留为 `.old`。

## 预期输出与失败分支

- 采集成功：输出出现 `[<TARGET_IP>]:<PORT> ssh-ed25519 AAAA...`，并可能带 `# <TARGET_IP>:<PORT> SSH-2.0-<软件版本>` 注释行，`rc=0`。
- 端口无监听：`ssh-keyscan` 无输出且 `rc=1`；`ssh` 报 `Connection refused`。
- 指纹输出格式：`<位数> SHA256:<指纹> [<TARGET_IP>]:<PORT> (ED25519)`。
- 查找不到：`ssh-keygen -F` 无输出且 `rc=1`；删除成功时打印 `# Host [<TARGET_IP>]:<PORT> found: line N` 与 `updated.`。

## 对应检测观测

- 流量的 SSH 握手与外连记录、防火墙日志中的端口探测。
- 目标 sshd 日志中的连接与认证失败记录，见 [口令攻击与凭据复用检测映射](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/检测映射.md)。
- 运营侧关注短期多端口扫描与基线外的 HostKey 变化，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 OpenSSH 10.6p1 靶场实测及 `man ssh`、`man ssh-keyscan`、`man ssh-keygen`。
