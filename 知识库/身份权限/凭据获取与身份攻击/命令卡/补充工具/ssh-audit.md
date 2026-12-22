# ssh-audit 与 SSH 服务审计（R-TOOL-14）

- 服务：SSH 服务端配置审计（算法协商、主机密钥、MAC、指纹） ｜ 端口：`<PORT>`（默认 22/tcp） ｜ 动作：对 SSH 服务做配置审计、输出 JSON、查询算法风险等级，并识别 PerSourcePenalties 惩罚现象 ｜ 工具：`ssh-audit` ｜ 适用系统与版本：Linux；ssh-audit 3.9.x（pip 安装）；目标 OpenSSH 9.x–10.x ｜ 前提：目标 SSH 端口可达且已授权；OpenSSH 10.x 的 `PerSourcePenalties` 会在重复探测后临时惩罚来源 IP ｜ 占位符：`<HOST>`、`<PORT>` ｜ 证据状态：靶场实测

## 审计与 JSON

`ssh-audit -p <PORT> <HOST>`
条件：对目标 SSH 做一次完整审计时使用；只跑一次，避免连续探测触发惩罚。
作用：`-p` 指定端口；输出含 `(gen) banner: SSH-2.0-OpenSSH_...`、`(gen) compatibility:`、`(kex)`/`(key)`/`(enc)`/`(mac)` 算法列表与 `[info]`/`[warn]`/`[fail]` 标记、主机指纹 `(fingerprint)`，以及 `(rec) recommendations`（建议禁用的算法项，如 `-ecdh-sha2-*`、`-hmac-sha1`）。带 `[info]` 的后量子密钥交换、`[warn]` 的 64 位 MAC 标签、`[fail]` 的 SHA-1 与 3DES 等需按合规要求解读。
`ssh-audit -j -p <PORT> <HOST>`
条件：需要机器可读的结构化结果时使用；JSON 选项在本版本为 `-j`（`--json` 不被识别）。
作用：输出提示行后接 JSON，含 `banner`、`kex`、`enc`、`mac`、`fingerprints`、`cves`、`recommendations` 等字段。若被 sshd 惩罚，可能只得到空的或极小的 JSON 且无有效字段。
`ssh-audit --lookup ssh-rsa,3des-cbc`
条件：查询特定算法或密钥类型的风险等级、无需连接目标时使用；多个用逗号分隔。
作用：`--lookup` 只查内置算法库；输出如 `ssh-rsa [fail] broken SHA-1`、`3des-cbc [fail] broken & deprecated 3DES cipher`。

## PerSourcePenalties 现象与正确读法

OpenSSH 10.x 默认启用 `PerSourcePenalties`，`sshd -T` 可见类似 `PerSourcePenalties crash:90.000000 authfail:5.000000 noauth:1.000000 invaliduser:5.000000 ... max:600.000000 min:15.000000`。ssh-audit 会多次重连，触发 `noauth`、`invaliduser` 等惩罚后，后续连接被拒。读法：等待惩罚窗口（`min` 默认 15 秒起）或由管理员在授权环境重启 sshd 后再测，生产审计不要连续轰炸同一主机。

## 预期输出与失败分支

- `(gen) header: Not allowed at this time` 后跟 `[exception] did not receive banner: Connection reset by peer`：来源被 `PerSourcePenalties` 惩罚或限速；等待窗口、换授权来源或在隔离环境重测。
- `(gen) header: HTTP/1.1 400 Bad request syntax`：目标端口不是 SSH 服务（如误把 HTTP 端口当 SSH），先做端口/服务识别。
- `ssh-audit -1` 或 `--json` 报 `unrecognized arguments`：本版本选项是 `-j` 与 `-p`，没有 `-1`。
- 目标 IP 不可达或端口关闭：报连接错误超时；先用 `nc -vz <HOST> <PORT>` 确认。
- 指纹直接从 ssh-audit 的 `(fingerprint)` 段读取；若用 `ssh-keygen -l -f` 查私钥对应公钥时缺少 `.pub` 会报 `No such file`，不要据此判断密钥不存在。

## 对应检测观测

- 短时间内同一来源多次 SSH 握手并立即断开；服务端 `sshd -T` 的惩罚配置与 `sshd` 日志可印证来源被限。
- 服务端算法配置偏离基线（默认启用 SHA-1、3DES、NIST 曲线等）可定期审计并与变更记录比对。
- 攻击机侧进程命令行出现 `ssh-audit` 及 `--lookup`、`-j` 等参数特征明显。

## 来源与许可

- ssh-audit 3.9.x（jtesta），MIT；目标侧 OpenSSH 9.x–10.x，BSD 许可；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场指纹与输出记录。
